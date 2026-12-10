"""goblin command line. `prompt` and `init` are hand-parsed: no argparse on the hot path."""
from __future__ import annotations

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
            state.save_state(st)
            if r.changed and cfg_d.get("events", True):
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

    idle = _idle_seconds(state.read_config_cache())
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


def _stub(*_a, **_k) -> None:
    return None


def _int(val, default=None):
    try:
        return int(str(val).strip())
    except Exception:
        return default


def _record(opts: dict) -> None:
    """Event-log writer (design 8). Never writes state.json; config refresh is T19's job."""
    from . import events, gitinfo, state

    cfg = state.read_config_cache()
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
    state.save_state(st)
    if r.mood != prev and state.read_config_cache().get("events", True):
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
def cmd_status() -> None: _stub()
def cmd_doctor() -> None: _stub()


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
