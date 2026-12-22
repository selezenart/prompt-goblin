#!/usr/bin/env python3
"""Ctrl-C stress test for the zsh hook: does Ctrl-C at a moving goblin ever kill the interactive shell?

Real zsh in a pty (zsh -d -i, own HOME/ZDOTDIR/XDG_*, no user rc), a stub `goblin` that answers like the real one with
two 8-row frames per mood, and the hook file you name. Per press: type `q`, wait a random moment (so the key lands at
a random point of the ticker's step), press Ctrl-C, and look at what happened. A press is
  ok     a new prompt was drawn (zle-line-init of the shell wrote a line to a counter file),
  lost   no new prompt within --settle seconds (the key had no effect),
  death  the shell process is gone (the exit status or the signal is recorded).
A lost key is never retried (the leftover `q` is only cleared with Ctrl-U). After a death the session ends.

Only presses at a goblin that was seen moving count as evidence ("counted": both frames A and B were in the output of the
window before the press). Presses at a goblin that was not moving are "frozen" and reported on their own; a death at a
frozen goblin is still listed in `deaths` (with frozen=true).

--mode alrm sends SIGALRM from outside (type q, wait 0.03 to 0.11 s, signal, Enter): the hook's sleepy-time trap runs at a
random point of the ticker's step. --mode idle lets the shell's own timer fire (--idle seconds, then a command (it wakes the goblin)).

    python3 _tools/ctrlc_stress.py --hook src/prompt_goblin/hooks/zsh.sh --step 0.02 --presses 200 --sessions 3 --seed 1

--protocol frames   the hook asks `goblin status --frames` (this repo), the goblin moves at every prompt.
--protocol live     the hook asks `goblin status --brief --wake --live` (the hook of `main`): the goblin moves only above
                    the first prompt of a terminal, so use --presses 1 and many sessions.
Needs pexpect (the dev dependencies). Writes only under a temporary folder (--tmp, default: a new one) and removes it.
Prints one JSON line with the totals; exit status 1 if the shell died at least once.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import signal
import sys
import tempfile
import time

import pexpect

STUB = r"""#!/bin/sh
case "$1" in
  prompt)
    printf '%s\n%s' '[G:ok]' '(o_o)'
    case " $* " in *" --mood-line "*|*" --head "*) printf '\nok' ;; esac
    case " $* " in *" --head "*) printf '\n\nmood      ok (age 0)\ncounters  commands=1 fails=0 commits=0 pets=0' ;; esac
    ;;
  status)
    frames() {
      for f in A B; do
        for i in 1 2 3 4 5 6 7 8; do
          pad=; case $i in 4|5) pad='  ' ;; esac
          printf '%%{\033[0m%%}FRAME-%s row%s%%{\033[K%%}%s\n' "$f" "$i" "$pad"
        done
      done
    }
    case " $* " in
      *" --frames "*)
        printf 'pgframes 1 18\n'
        for m in ok happy love sad panic sleepy; do printf 'mood %s 0 %s %s\n' "$m" "$D" "$D"; frames; done ;;
      *" --live "*)
        printf 'pglive 20 %s %s\n' "$D" "$D"; frames ;;
    esac
    ;;
esac
exit 0
"""


def _ps(pid):
    """What the shell and its children are doing (state, kernel wait channel), for a shell that answers no key."""
    import subprocess
    kids = subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()
    r = subprocess.run(["ps", "-o", "pid=,ppid=,stat=,wchan=,command=", "-p", ",".join([str(pid)] + kids)],
                       capture_output=True, text=True)
    return " | ".join(l.strip()[:90] for l in r.stdout.splitlines())


def session(hook, step, presses, rng, protocol, settle, maxwait, tmp, pre=0.05, mode="ctrlc", idle=600, dump=False):
    home = os.path.join(tmp, "home")
    zdot = os.path.join(tmp, "zdot")
    bindir = os.path.join(tmp, "bin")
    for d in (home, zdot, bindir, os.path.join(tmp, "work")):
        os.makedirs(d, exist_ok=True)
    stub = os.path.join(bindir, "goblin")
    with open(stub, "w") as f:
        f.write(STUB)
    os.chmod(stub, 0o755)
    counter = os.path.join(zdot, "prompts")
    open(counter, "w").close()
    rc = "\n".join([
        "PS1='PGMARK> '", "PROMPT_EOL_MARK=''",
        "zmodload zsh/zle",
        # one line per new edit line (zle-line-init): a Ctrl-C at the prompt may not run precmd, but it always starts a new line
        '__count() { print -r -- p >> "%s" }; zle -N zle-line-init __count' % counter,
        "__GOBLIN_IDLE_S=%d" % idle, "__GOBLIN_PLACEMENT=default", "__GOBLIN_GREET=1", "__GOBLIN_REDRAW=1",
        'source "%s"' % os.path.abspath(hook),
        # --dump-frozen: Ctrl-T writes what the hook thinks and which zle -F handlers exist
        ('__dump() { { print "lfd=[$__goblin_lfd] lpid=[$__goblin_lpid] lset=${#__goblin_lset} gob=[$__goblin_gob] '
         'off=[$__goblin_off] asleep=[$__goblin_asleep] llw=[$__goblin_llw] lsize=[$__goblin_lsize] now=[$COLUMNS:$LINES] '
         'eq=$([[ $PROMPT == "$__goblin_lset" ]] && echo y || echo n) rows=[$__goblin_nrows]"; zle -F -L; print kids: $(pgrep -P $$ | tr "\\n" " ") } '
         '> "$ZDOTDIR/dump" 2>&1 }; zle -N __dump; bindkey "^T" __dump') if dump else "", ""])
    with open(os.path.join(zdot, ".zshrc"), "w") as f:
        f.write(rc)
    env = {"HOME": home, "ZDOTDIR": zdot, "PATH": bindir + ":/usr/bin:/bin:/usr/sbin:/sbin", "TERM": "xterm-256color",
           "LANG": "en_US.UTF-8", "XDG_STATE_HOME": os.path.join(tmp, "state"), "XDG_CONFIG_HOME": os.path.join(tmp, "config"),
           "XDG_DATA_HOME": os.path.join(tmp, "data"), "USELESS_FRIENDS_EVENTS": os.path.join(tmp, "events.jsonl"),
           "D": str(max(1, int(round(step * 100)))), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    zsh = shutil.which("zsh")
    child = pexpect.spawn(zsh, ["-d", "-i"], env=env, cwd=os.path.join(tmp, "work"), encoding="utf-8",
                          dimensions=(24, 100), timeout=10)
    child.delaybeforesend = 0.0
    # counted = at a goblin that was seen moving (both frames in the window before the press); frozen = it was not
    res = {"counted": 0, "ok": 0, "lost": 0, "frozen": 0, "frozen_ok": 0, "frozen_lost": 0, "deaths": [],
           "start_failed": False}
    window = max(0.25, 2.5 * step + 0.1)

    def prompts():
        with open(counter) as f:
            return len(f.read().split())

    def drain(secs):
        """Read for `secs`; returns the text seen (None if the shell closed the pty)."""
        end = time.time() + secs
        seen = []
        while time.time() < end:
            try:
                seen.append(child.read_nonblocking(65536, timeout=min(0.02, max(0.001, end - time.time()))))
            except pexpect.TIMEOUT:
                pass
            except pexpect.EOF:
                return None
        return "".join(seen)

    def dead(frozen):
        if child.isalive():
            return None
        child.close()
        return {"exitstatus": child.exitstatus, "signalstatus": child.signalstatus, "frozen": frozen,
                "signal": (signal.Signals(child.signalstatus).name if child.signalstatus else None)}

    def await_prompt(before):
        end = time.time() + settle
        while prompts() == before and time.time() < end and child.isalive():
            drain(0.01)

    frozen = False
    try:
        end = time.time() + 10
        while prompts() < 1 and time.time() < end:
            drain(0.05)
        if prompts() < 1:
            res["start_failed"] = True
            return res
        drain(0.6)                                                   # zle must be reading before the first key
        for _ in range(presses):
            seen = drain(window) or ""
            frozen = not ("FRAME-A" in seen and "FRAME-B" in seen)
            before = prompts()
            if mode == "idle":
                drain(idle + 0.5)                                    # the shell's own timer fires inside this
                d = dead(frozen)
                if d is not None:
                    res["deaths"].append(d)
                    break
                child.send("q\r")                                    # a real command wakes the goblin: a new idle period
                await_prompt(before)
                ok = prompts() > before
            elif mode == "alrm":
                child.send("q")
                drain(pre)
                drain(rng.uniform(0.03, 0.11))
                os.kill(child.pid, signal.SIGALRM)                   # from outside, at a random point of the step
                child.send("\r")
                await_prompt(before)
                ok = prompts() > before
            else:
                child.send("q")
                drain(pre)
                drain(rng.uniform(0, maxwait))
                child.send("\x03")
                await_prompt(before)
                ok = prompts() > before
            d = dead(frozen)
            if d is not None:
                res["deaths"].append(d)
                if not frozen:
                    res["counted"] += 1
                break
            key = ("frozen_" if frozen else "")
            if frozen:
                res["frozen"] += 1
                if dump and "frozen_dump" not in res:
                    res["frozen_seen"] = "%d bytes: %r" % (len(seen), seen[-160:])
                    child.send("\x14")
                    drain(0.5)
                    try:
                        with open(os.path.join(zdot, "dump")) as f:
                            res["frozen_dump"] = f.read().strip()
                    except OSError:
                        res["frozen_dump"] = "(no dump) " + _ps(child.pid)
            else:
                res["counted"] += 1
            if ok:
                res[key + "ok"] += 1
                drain(0.25)                                          # the new prompt's zle must be reading
            else:
                res[key + "lost"] += 1
                child.send("\x15")                                   # clear the leftover text; no second Ctrl-C
                drain(0.15)
        else:
            child.sendline("exit")
            child.expect(pexpect.EOF, timeout=5)
    except (pexpect.EOF, OSError):
        d = dead(frozen) or {"exitstatus": None, "signalstatus": None, "signal": None, "frozen": frozen}
        res["deaths"].append(d)
    finally:
        try:
            child.close(force=True)
        except Exception:
            pass
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hook", required=True, help="the hook file to load (src/prompt_goblin/hooks/zsh.sh)")
    ap.add_argument("--step", type=float, default=0.2, help="ticker step in seconds (stub durations)")
    ap.add_argument("--presses", type=int, default=100, help="presses (signals, idle periods) per session")
    ap.add_argument("--mode", choices=("ctrlc", "alrm", "idle"), default="ctrlc",
                    help="ctrlc: type q, wait, Ctrl-C. alrm: type q, wait 0.03-0.11 s, SIGALRM from outside, Enter. "
                         "idle: do nothing for --idle seconds so that the shell's own timer (TMOUT) fires, then Enter")
    ap.add_argument("--idle", type=int, default=1, help="idle mode: seconds of the shell's timer (__GOBLIN_IDLE_S)")
    ap.add_argument("--sessions", type=int, default=3)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--protocol", choices=("frames", "live"), default="frames")
    ap.add_argument("--settle", type=float, default=1.5, help="seconds to wait for a new prompt after Ctrl-C")
    ap.add_argument("--maxwait", type=float, default=None, help="longest random wait before Ctrl-C (default 3 steps + 0.1 s)")
    ap.add_argument("--pre", type=float, default=0.05, help="seconds between the typed `q` and the random wait")
    ap.add_argument("--dump-frozen", action="store_true", help="on the first frozen goblin, ask the shell for its state (Ctrl-T)")
    ap.add_argument("--tmp", default=None)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    maxwait = a.maxwait if a.maxwait is not None else 3 * a.step + 0.1
    base = a.tmp or tempfile.mkdtemp(prefix="ctrlc-stress-")
    tot = {"counted": 0, "ok": 0, "lost": 0, "frozen": 0, "frozen_ok": 0, "frozen_lost": 0, "deaths": [], "sessions": 0,
           "start_failed": 0}
    try:
        for i in range(a.sessions):
            tmp = os.path.join(base, "s%d" % i)
            r = session(a.hook, a.step, a.presses, rng, a.protocol, a.settle, maxwait, tmp, a.pre, a.mode,
                        a.idle if a.mode == "idle" else 600, a.dump_frozen)
            if "frozen_dump" in r:
                tot.setdefault("frozen_dumps", []).append(r["frozen_dump"] + " || " + r["frozen_seen"])
            shutil.rmtree(tmp, ignore_errors=True)
            tot["sessions"] += 1
            for k in ("counted", "ok", "lost", "frozen", "frozen_ok", "frozen_lost"):
                tot[k] += r[k]
            tot["start_failed"] += int(r["start_failed"])
            tot["deaths"] += r["deaths"]
    finally:
        if not a.tmp:
            shutil.rmtree(base, ignore_errors=True)
    out = {"hook": os.path.basename(a.hook), "mode": a.mode, "step": a.step, "seed": a.seed, "protocol": a.protocol, **tot,
           "death_count": len(tot["deaths"])}
    print(json.dumps(out))
    return 1 if tot["deaths"] else 0


if __name__ == "__main__":
    sys.exit(main())
