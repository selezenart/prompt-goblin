#!/usr/bin/env python3
"""Ctrl-C stress test for the zsh hook: does Ctrl-C at a moving goblin ever kill the interactive shell?

Real zsh in a pty (zsh -d -i, own HOME/ZDOTDIR/XDG_*, no user rc), a stub `goblin` that answers like the real one with
two 8-row frames per mood, and the hook file you name. Per press: type `q`, wait a random moment (so the key lands at
a random point of the ticker's step), press Ctrl-C, and look at what happened. A press is
  ok     a new prompt was drawn (zle-line-init of the shell wrote a line to a counter file),
  lost   no new prompt within --settle seconds (the key had no effect),
  death  the shell process is gone (the exit status or the signal is recorded).
A lost key is never retried (the leftover `q` is only cleared with Ctrl-U). After a death the session ends.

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


def session(hook, step, presses, rng, protocol, settle, maxwait, tmp, pre=0.05):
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
        "__GOBLIN_IDLE_S=600", "__GOBLIN_PLACEMENT=default", "__GOBLIN_GREET=1", "__GOBLIN_REDRAW=1",
        'source "%s"' % os.path.abspath(hook), ""])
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
    res = {"presses": 0, "ok": 0, "lost": 0, "deaths": [], "start_failed": False}

    def prompts():
        with open(counter) as f:
            return len(f.read().split())

    def drain(secs):
        end = time.time() + secs
        while time.time() < end:
            try:
                child.read_nonblocking(65536, timeout=min(0.02, max(0.001, end - time.time())))
            except pexpect.TIMEOUT:
                pass
            except pexpect.EOF:
                return False
        return True

    def dead():
        if child.isalive():
            return None
        child.close()
        return {"exitstatus": child.exitstatus, "signalstatus": child.signalstatus,
                "signal": (signal.Signals(child.signalstatus).name if child.signalstatus else None)}

    try:
        end = time.time() + 10
        while prompts() < 1 and time.time() < end:
            drain(0.05)
        if prompts() < 1:
            res["start_failed"] = True
            return res
        drain(0.6)                                                   # zle must be reading before the first key
        for _ in range(presses):
            child.send("q")
            drain(pre)
            drain(rng.uniform(0, maxwait))
            before = prompts()
            child.send("\x03")
            res["presses"] += 1
            end = time.time() + settle
            while prompts() == before and time.time() < end and child.isalive():
                drain(0.01)
            d = dead()
            if d is not None:
                res["deaths"].append(d)
                break
            if prompts() > before:
                res["ok"] += 1
                drain(0.25)                                          # the new prompt's zle must be reading
            else:
                res["lost"] += 1
                child.send("\x15")                                   # clear the leftover text; no second Ctrl-C
                drain(0.15)
        else:
            child.sendline("exit")
            child.expect(pexpect.EOF, timeout=5)
    except (pexpect.EOF, OSError):
        d = dead() or {"exitstatus": None, "signalstatus": None, "signal": None}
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
    ap.add_argument("--presses", type=int, default=100, help="Ctrl-C presses per session")
    ap.add_argument("--sessions", type=int, default=3)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--protocol", choices=("frames", "live"), default="frames")
    ap.add_argument("--settle", type=float, default=1.5, help="seconds to wait for a new prompt after Ctrl-C")
    ap.add_argument("--maxwait", type=float, default=None, help="longest random wait before Ctrl-C (default 3 steps + 0.1 s)")
    ap.add_argument("--pre", type=float, default=0.05, help="seconds between the typed `q` and the random wait")
    ap.add_argument("--tmp", default=None)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    maxwait = a.maxwait if a.maxwait is not None else 3 * a.step + 0.1
    base = a.tmp or tempfile.mkdtemp(prefix="ctrlc-stress-")
    tot = {"presses": 0, "ok": 0, "lost": 0, "deaths": [], "sessions": 0, "start_failed": 0}
    try:
        for i in range(a.sessions):
            tmp = os.path.join(base, "s%d" % i)
            r = session(a.hook, a.step, a.presses, rng, a.protocol, a.settle, maxwait, tmp, a.pre)
            shutil.rmtree(tmp, ignore_errors=True)
            tot["sessions"] += 1
            tot["presses"] += r["presses"]
            tot["ok"] += r["ok"]
            tot["lost"] += r["lost"]
            tot["start_failed"] += int(r["start_failed"])
            tot["deaths"] += r["deaths"]
    finally:
        if not a.tmp:
            shutil.rmtree(base, ignore_errors=True)
    out = {"hook": os.path.basename(a.hook), "step": a.step, "seed": a.seed, "protocol": a.protocol, **tot,
           "death_count": len(tot["deaths"])}
    print(json.dumps(out))
    return 1 if tot["deaths"] else 0


if __name__ == "__main__":
    sys.exit(main())
