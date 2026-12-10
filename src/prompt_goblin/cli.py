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
        except Exception:
            _debug()
    sys.stdout.write(out)
    sys.stdout.flush()


def _idle_seconds(cfg: dict) -> int:
    """Baked idle threshold in seconds: 1..1440 minutes, else the 10 minute default. Never raises."""
    try:
        minutes = float(cfg.get("idle_minutes", 10))
        if not (minutes == minutes) or minutes in (float("inf"), float("-inf")) or minutes > 1440:
            return 600
        return max(1, int(round(minutes * 60)))
    except Exception:
        return 600


def cmd_init(shell: str) -> None:
    if shell not in ("zsh", "bash"):
        return
    from . import state

    idle = _idle_seconds(state.read_config_cache())
    parts = ["__GOBLIN_IDLE_S=%d\n__GOBLIN_PLACEMENT=${GOBLIN_PLACEMENT:-default}\n" % idle]
    hooks = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hooks")
    names = ["zsh.sh"] if shell == "zsh" else ["bash-preexec.sh", "bash.sh"]
    for name in names:
        path = os.path.join(hooks, name)
        if not os.path.isfile(path):
            continue
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        parts.append(text if text.endswith("\n") else text + "\n")
    sys.stdout.write("".join(parts))
    sys.stdout.flush()


def _stub(*_a, **_k) -> None:
    return None


def cmd_record(ns=None) -> None: _stub()
def cmd_pet() -> None: _stub()
def cmd_feed() -> None: _stub()
def cmd_sleep() -> None: _stub()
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

    p = argparse.ArgumentParser(prog="goblin")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("init").add_argument("shell", choices=("zsh", "bash"))
    rec = sub.add_parser("record")
    for f in ("--exit", "--w1", "--w2", "--duration"):
        rec.add_argument(f, default="")
    for name in ("pet", "feed", "sleep", "status", "doctor"):
        sub.add_parser(name)
    ns = p.parse_args(argv)
    table = {"record": lambda: cmd_record(ns), "pet": cmd_pet, "feed": cmd_feed,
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
