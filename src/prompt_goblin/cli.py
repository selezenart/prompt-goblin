"""goblin command line. `prompt` and `init` are hand-parsed: no argparse on the hot path."""
from __future__ import annotations

import json
import os
import sys

_FLAGS_WITH_VALUE = ("shell", "exit", "w1", "w2", "idle-s", "duration")
_BOOL_FLAGS = ("rmrf", "no-cmd")


def parse_prompt_args(argv: list) -> dict:
    """--flag=value and --flag value (next token verbatim); unknown flags ignored."""
    opts = {}
    i = 0
    n = len(argv)
    while i < n:
        tok = argv[i]
        i += 1
        if not tok.startswith("--"):
            continue
        name, eq, val = tok[2:].partition("=")
        if name in _BOOL_FLAGS:
            opts[name] = True
        elif name in _FLAGS_WITH_VALUE:
            if not eq:
                if i >= n:
                    raise ValueError("missing value for --" + name)
                val = argv[i]
                i += 1
            opts[name] = val
    return opts


def cmd_prompt(opts: dict) -> None:
    import time

    from . import faces, mood, state

    shell = opts.get("shell", "zsh")
    if shell not in ("zsh", "bash"):
        shell = "zsh"
    cfg_d = state.read_config_cache()
    cfg = mood.Cfg.from_dict(cfg_d)
    st = state.load_state()
    idle_s = float(opts.get("idle-s") or 0)
    cmd = None
    if not opts.get("no-cmd"):
        cmd = mood.Cmd(int(opts.get("exit") or 0), opts.get("w1", ""), opts.get("w2", ""),
                       bool(opts.get("rmrf")))
    r = mood.step(st["mood"], st["mood_age"], cmd, idle_s, cfg)
    color = bool(cfg_d.get("color", True)) and not os.environ.get("NO_COLOR")
    seg = faces.render(r.display, r.badge, shell, color)
    plain = faces.render_plain(r.display, r.badge)
    out = seg + "\n" + plain
    if cmd is not None and cmd.w1 != "goblin" and cmd.exit_code not in mood.SIGNAL_EXITS:
        try:
            c = st["counters"]
            c["commands"] += 1
            if cmd.exit_code != 0:
                c["fails"] += 1
            if mood.classify(cmd, cfg) == "love":
                c["commits"] += 1
            st["mood"] = r.mood
            st["mood_age"] = r.mood_age
            st["last_prompt_ts"] = time.time()
            st["last_segment"] = plain
            saved = state.save_state(st)
            if saved and r.changed and cfg_d.get("events", True):
                from . import events    # lazy: design 2.1, only on a persisted mood change
                events.append_event("mood", {"mood": r.mood})
        except Exception:
            _debug()
    sys.stdout.write(out)
    sys.stdout.flush()


def _idle_seconds(cfg: dict) -> int:
    """Baked idle threshold in seconds: 1..1440 minutes, else the 10 minute default. Never raises."""
    try:
        import math

        minutes = float(cfg.get("idle_minutes", 10))
        if not (minutes == minutes) or minutes in (float("inf"), float("-inf")) or minutes > 1440:
            return 600
        return max(1, int(math.ceil(minutes * 60)))
    except Exception:
        return 600


def cmd_init(shell: str) -> None:
    if shell not in ("zsh", "bash"):
        return
    from . import state

    idle = _idle_seconds(_refreshed_config(state))
    parts = ["__GOBLIN_IDLE_S=%d\n__GOBLIN_PLACEMENT=${GOBLIN_PLACEMENT:-default}\n" % idle]
    hooks = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hooks")
    def _read(name: str) -> str:
        path = os.path.join(hooks, name)
        if not os.path.isfile(path):
            return ":\n"   # a missing hook file (broken install) must still be valid shell inside `if`
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        return text if text.endswith("\n") else text + "\n"

    if shell == "zsh":
        parts.append(_read("zsh.sh"))
    else:
        # design 6.2: the vendored bash-preexec has top-level `return`s, which would abort the
        # user's .bashrc when eval'ed. Wrap it in a function (its `return`s only leave that
        # function), call it once, drop it. A bash-preexec the user already loaded wins.
        parts.append(
            "__goblin_init() {\n"
            "[[ $- == *i* ]] || return 0\n"
            "command -v goblin >/dev/null 2>&1 || return 0\n"
            'if [[ -z "${bash_preexec_imported:-}${__bp_imported:-}" ]]; then\n'
            + _read("bash-preexec.sh")
            + "fi\n"
            # bash-preexec must never rewrite HISTCONTROL (it strips ignorespace, which people
            # use to keep secrets out of history). It installs at the first prompt, after this.
            + "declare -F __bp_adjust_histcontrol >/dev/null 2>&1 && __bp_adjust_histcontrol() { :; }\n"
            + _read("bash.sh")
            + "}\n__goblin_init\nunset -f __goblin_init\n"
        )
    sys.stdout.write("".join(parts))
    sys.stdout.flush()


def _refreshed_config(state) -> dict:
    """Recompile config.cache.json if config.toml changed, return the config. Never raises.
    Lazy import: `prompt` never loads config.py (design 2.1)."""
    try:
        from . import config

        return config.refresh_cache()
    except Exception:
        _debug()
        return state.read_config_cache()


def _int(val, default=None):
    try:
        return int(str(val).strip())
    except Exception:
        return default


def _record(opts: dict) -> None:
    """Event-log writer (design 8). Never writes state.json."""
    from . import events, gitinfo, state

    cfg = _refreshed_config(state)
    if not cfg.get("events", True):
        return
    ec = _int(opts.get("exit"))
    if ec is None:                      # garbage argv: nothing sensible to log
        return
    w1 = opts.get("w1") or ""
    w2 = opts.get("w2") or ""
    ms = max(0, _int(opts.get("duration"), 0))
    name = None if (ec == 127 or not w1) else w1[:64]
    events.append_event("command", {"name": name, "exit_code": ec, "duration_ms": ms})
    try:
        if w1 == "norminette":
            events.append_event("norminette", {"ok": ec == 0, "errors": None})
        if gitinfo.is_commit(w1, w2, ec, cfg.get("commit_aliases", [])):
            info = gitinfo.head_commit(os.getcwd())
            if info:
                if not cfg.get("log_commit_messages", True):
                    info["message"] = None
                events.append_event("commit", info)
    except Exception:
        _debug()
    events.maybe_trim()


def cmd_record(ns=None) -> None:
    """Fully silent: never prints, never raises."""
    try:
        opts = {k: getattr(ns, k, "") for k in ("exit", "w1", "w2", "duration")}
        _record(opts)
    except Exception:
        _debug()


def _force_and_save(mood_name: str, pets: int) -> None:
    import time

    from . import faces, mood, state

    st = state.load_state()
    prev = st["mood"]
    r = mood.force(mood_name)
    st["mood"] = r.mood
    st["mood_age"] = r.mood_age
    st["counters"]["pets"] += pets
    st["last_prompt_ts"] = time.time()
    st["last_segment"] = faces.render_plain(r.display, None)
    saved = state.save_state(st)
    if saved and r.mood != prev and _refreshed_config(state).get("events", True):
        from . import events

        events.append_event("mood", {"mood": r.mood})
        events.maybe_trim()


def _say(lines: tuple) -> None:
    import random

    sys.stdout.write(random.choice(lines) + "\n")


def cmd_pet() -> None:
    from . import faces

    _force_and_save("love", 1)
    _say(faces.PET_LINES)


def cmd_feed() -> None:
    from . import faces

    _force_and_save("love", 1)
    _say(faces.FEED_LINES)


def cmd_sleep() -> None:
    _force_and_save("sleepy", 0)
def _clean(v) -> str:
    """Printable text only: control and escape characters become '?' (a log line is untrusted)."""
    return "".join(c if (c.isprintable() and c not in "\x7f") else "?" for c in str(v))[:300]


def cmd_status() -> None:
    """Mood, counters, last 5 events as stored, and the file paths. Read-only; never raises."""
    try:
        from . import config, events, state

        st = state.load_state()
        c = st["counters"]
        lines = ["mood      %s (age %d)" % (st["mood"], st["mood_age"]),
                 "counters  commands=%d fails=%d commits=%d pets=%d"
                 % (c["commands"], c["fails"], c["commits"], c["pets"])]
        recent = events.read_recent(5)
        lines.append("last events (%d):" % len(recent) if recent else "last events: none")
        for o in recent:
            lines.append("  %s  %s  %s" % (_clean(o.get("ts", "")), _clean(o.get("event", "")),
                                           _clean(json.dumps(o.get("data"), ensure_ascii=False,
                                                             separators=(",", ":")))))
        lines += ["events    " + events.events_path(), "config    " + config.config_path(),
                  "state     " + state.state_path()]
        sys.stdout.write("\n".join(lines) + "\n")
    except Exception:
        _debug()


_DOCTOR_RUNS = 20
_DOCTOR_WARN_P95_MS = 50.0


def _mode_problem(path):
    """None if path is missing or private, else a short note. Read-only."""
    try:
        m = os.stat(path).st_mode & 0o777
    except OSError:
        return None
    return None if not (m & 0o077) else "mode %04o, expected %s" % (
        m, "0700" if os.path.isdir(path) else "0600")


def _writable(path):
    """(ok, note): path itself if it exists, else the nearest existing parent."""
    p = path
    while p and not os.path.exists(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return os.access(p, os.W_OK), p


def _chk_hook():
    if os.environ.get("GOBLIN_HOOK") == "1":
        return "ok", "hook", "GOBLIN_HOOK=1"
    sh = os.path.basename(os.environ.get("SHELL", ""))
    sh = sh if sh in ("zsh", "bash") else "zsh"
    return "fail", "hook", "GOBLIN_HOOK is not 1: add the `eval \"$(goblin init %s)\"` line to your rc file (last), then open a new shell" % sh


def _chk_hook_shell():
    v = os.environ.get("GOBLIN_HOOK_SHELL", "")
    if v in ("zsh", "bash"):
        return "ok", "hook-shell", v
    if not v:
        return "fail", "hook-shell", "GOBLIN_HOOK_SHELL is not set (the hook is not active in this shell)"
    return "fail", "hook-shell", "unknown value %r (expected zsh or bash)" % v[:20]


def _chk_state_dir(state):
    d = state.state_dir()
    if not os.path.isdir(d):
        ok, near = _writable(d)
        return ("ok" if ok else "fail"), "state-dir", "%s not created yet (made on first prompt)%s" % (
            d, "" if ok else "; %s is not writable" % near)
    if not os.access(d, os.W_OK | os.X_OK):
        return "fail", "state-dir", "%s is not writable" % d
    prob = _mode_problem(d)
    return ("warn", "state-dir", "%s %s" % (d, prob)) if prob else ("ok", "state-dir", "%s writable, 0700" % d)


def _chk_state_files(state):
    found, bad = 0, []
    for p in (state.state_path(), state.cache_path()):
        if os.path.exists(p):
            found += 1
            if not os.access(p, os.W_OK):
                bad.append("%s not writable" % os.path.basename(p))
            prob = _mode_problem(p)
            if prob:
                bad.append("%s %s" % (os.path.basename(p), prob))
    if bad:
        return "warn", "state-files", "; ".join(bad)
    if not found:
        return "ok", "state-files", "none yet (made on first prompt)"
    return "ok", "state-files", "%d of 2 present, writable, 0600" % found


def _chk_events(events):
    p = events.events_path()
    d = os.path.dirname(p)
    notes = []
    level = "ok"
    if os.path.exists(p):
        if not os.access(p, os.W_OK):
            level = "fail"
            notes.append("log not writable")
        prob = _mode_problem(p)
        if prob:
            level = "warn" if level == "ok" else level
            notes.append("log " + prob)
    else:
        ok, near = _writable(d)
        if not ok:
            level = "fail"
            notes.append("%s is not writable" % near)
        else:
            notes.append("not created yet")
    if os.path.isdir(d):
        prob = _mode_problem(d)
        if prob and os.path.basename(d) == "useless-friends":
            level = "warn" if level == "ok" else level
            notes.append("folder " + prob)
    return level, "events-file", "%s (%s)" % (p, ", ".join(notes) or "writable, 0600")


def _chk_config(config, state):
    path = config.config_path()
    if not os.path.exists(path):
        return "ok", "config", "%s not present (defaults)" % path
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = config._load_toml(f.read())
    except Exception:
        return "warn", "config", "%s does not parse, defaults are used" % path
    dropped = [k for k in raw if k in state.DEFAULT_CONFIG and not config._valid(k, raw[k])] if isinstance(raw, dict) else []
    if dropped:
        return "warn", "config", "invalid value ignored for: " + ", ".join(sorted(dropped))
    return "ok", "config", path


def _chk_python():
    v = sys.version_info
    ver = "%d.%d.%d" % (v[0], v[1], v[2])
    return ("ok" if v >= (3, 9) else "warn"), "python", ver + ("" if v >= (3, 9) else " (3.9+ is supported)")


def _chk_shell():
    login = os.path.basename(os.environ.get("SHELL", "")) or "unknown"
    hook = os.environ.get("GOBLIN_HOOK_SHELL", "") or "none"
    return ("ok" if login in ("zsh", "bash") or hook in ("zsh", "bash") else "warn"), "shell", \
        "login shell %s, hook shell %s" % (login, hook)


def _chk_bash_preexec():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hooks", "bash-preexec.sh")
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f.read(2000).splitlines():
                if line.startswith("# Release:"):
                    return "ok", "bash-preexec", "vendored " + line.split()[2]
    except OSError:
        pass
    return "warn", "bash-preexec", "vendored copy not found (broken install?)"


_LIVE_OFF = {
    "user-tmout": "your own TMOUT is set in zsh",
    "user-trapalrm": "you define your own TRAPALRM",
    "user-alrm-trap": "you have your own `trap ... ALRM`",
    "probe-failed": "the trap probe could not be read",
    "no-zsh-system": "zsh/system module is unavailable",
    "state-dir": "the state folder is not a private 0700 folder of yours",
    "no-idle": "no valid idle time was baked in",
}


def _chk_tmout(cfg):
    """Live-sleep status, from GOBLIN_LIVE_SLEEP exported by the hook (a child process cannot see
    unexported shell variables such as TMOUT)."""
    idle = _idle_seconds(cfg)
    base = "baked idle %ds" % idle
    v = os.environ.get("GOBLIN_LIVE_SLEEP")
    if v is None:
        return "warn", "tmout", "hook not loaded in this shell, live-sleep status unknown (%s)" % base
    if v == "on":
        return "ok", "tmout", "live sleep on (%s)" % base
    if v == "off:bash":
        return "ok", "tmout", ("live sleep is zsh-only, bash snorts on the next command (%s); "
                               "a TMOUT in bash is its own auto-logout, unrelated to the goblin" % base)
    reason = v[4:] if v.startswith("off:") else v
    why = _LIVE_OFF.get(reason, "reason %r" % reason[:20])
    if reason in ("user-tmout", "user-trapalrm", "user-alrm-trap"):
        return "warn", "tmout", ("live sleep is off: %s (%s). Snort still works. For live sleep, remove it "
                                 "and keep the eval line last in .zshrc" % (why, base))
    return "warn", "tmout", "live sleep is off: %s (%s)" % (why, base)


def _chk_timing():
    import shutil
    import tempfile
    import time
    import subprocess

    exe = os.path.join(os.path.dirname(sys.executable), "goblin")
    if not os.path.isfile(exe):
        exe = shutil.which("goblin") or ""
    cmd = [exe] if exe else [sys.executable, "-c",
                             "import sys;from prompt_goblin.cli import main;sys.exit(main(sys.argv[1:]))"]
    args = ["prompt", "--shell=zsh", "--exit=0", "--w1=ls", "--w2=", "--idle-s=0"]
    times = []
    with tempfile.TemporaryDirectory(prefix="goblin-doctor-") as tmp:
        env = dict(os.environ, XDG_STATE_HOME=tmp, XDG_CONFIG_HOME=tmp, XDG_DATA_HOME=tmp,
                   USELESS_FRIENDS_EVENTS=os.path.join(tmp, "events.jsonl"), NO_COLOR="1")
        env.pop("GOBLIN_DEBUG", None)
        for _ in range(_DOCTOR_RUNS):
            t0 = time.perf_counter()
            r = subprocess.run(cmd + args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               stdin=subprocess.DEVNULL, env=env, cwd=tmp, timeout=10)
            times.append((time.perf_counter() - t0) * 1000.0)
            if r.returncode != 0:
                return "warn", "timing", "goblin prompt exited %d" % r.returncode
    times.sort()
    import statistics
    p50 = statistics.median(times)
    p95 = times[int(round(0.95 * len(times))) - 1]
    detail = "p50 %.0f ms, p95 %.0f ms over %d runs" % (p50, p95, len(times))
    if p95 > _DOCTOR_WARN_P95_MS:
        return "warn", "timing", detail + " (above %d ms)" % _DOCTOR_WARN_P95_MS
    return "ok", "timing", detail


def cmd_doctor() -> None:
    """One line per check: `ok|warn|fail  <check>  <detail>`. Read-only, never raises, exit 0."""
    try:
        from . import config, events, state

        try:
            cfg = state.read_config_cache()
        except Exception:
            cfg = {}
        checks = [("hook", _chk_hook), ("hook-shell", _chk_hook_shell),
                  ("state-dir", lambda: _chk_state_dir(state)), ("state-files", lambda: _chk_state_files(state)),
                  ("events-file", lambda: _chk_events(events)), ("config", lambda: _chk_config(config, state)),
                  ("python", _chk_python), ("shell", _chk_shell)]
        if os.environ.get("GOBLIN_HOOK_SHELL") == "bash":
            checks.append(("bash-preexec", _chk_bash_preexec))
        checks += [("tmout", lambda: _chk_tmout(cfg)), ("timing", _chk_timing)]
        for cname, chk in checks:
            try:
                level, name, detail = chk()
            except Exception:
                _debug()
                level, name, detail = "warn", cname, "could not run"
            sys.stdout.write("%-4s  %s  %s\n" % (level, name, detail))
            sys.stdout.flush()
    except Exception:
        _debug()


def _quiet_stdout() -> None:
    """Reader closed the pipe: point stdout at devnull so shutdown does not complain."""
    try:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except Exception:
        pass


def _debug() -> None:
    if os.environ.get("GOBLIN_DEBUG") == "1":
        import traceback

        traceback.print_exc()


def _dispatch_other(argv: list) -> None:
    import argparse

    class _Quiet(argparse.ArgumentParser):
        def error(self, message):
            raise SystemExit(0)

    if argv and argv[0] == "record":      # silent: unknown args and bad values are ignored
        rp = _Quiet(prog="goblin record", add_help=False)
        for f in ("--exit", "--w1", "--w2", "--duration"):
            rp.add_argument(f, default="")
        ns, _extra = rp.parse_known_args(argv[1:])
        cmd_record(ns)
        return
    p = argparse.ArgumentParser(prog="goblin")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("init").add_argument("shell", choices=("zsh", "bash"))
    for name in ("pet", "feed", "sleep", "status", "doctor"):
        sub.add_parser(name)
    ns = p.parse_args(argv)
    table = {"pet": cmd_pet, "feed": cmd_feed,
             "sleep": cmd_sleep, "status": cmd_status, "doctor": cmd_doctor}
    fn = table.get(ns.cmd)
    if fn:
        fn()


def main(argv: "Optional[list]" = None) -> int:
    try:
        args = list(sys.argv[1:] if argv is None else argv)
        if args and args[0] == "prompt":
            cmd_prompt(parse_prompt_args(args[1:]))
        elif args and args[0] == "init":
            cmd_init(args[1] if len(args) > 1 else "")
        else:
            _dispatch_other(args)
    except BaseException as e:
        if isinstance(e, BrokenPipeError):
            _quiet_stdout()
        elif not isinstance(e, SystemExit):
            _debug()
    try:
        sys.stdout.flush()
    except BaseException:
        _quiet_stdout()
    return 0


if __name__ == "__main__":
    sys.exit(main())
