"""pty tests for zsh live sleep (TMOUT / TRAPALRM). Stub goblin, small idle value, tolerant timing."""
from __future__ import annotations

import re
import shutil
import time

import pytest

from shellpty import MARK, Session

pytestmark = pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not installed")

IDLE = 2
# After the hook is loaded, replace the stub so a sleepy render is distinguishable.
SWAP = r'''
cat > "$HOME/../bin/goblin" <<'EOS'
#!/bin/sh
printf '%s\n' "$*" >> "$STUB_LOG"
case "$1" in prompt)
  case "$*" in *--no-cmd*--idle-s=*) printf '[G:sleepy]\n(-_-)';; *) printf '[G:ok]\n(o_o)';; esac;;
esac
exit 0
EOS
'''


def idle_calls(s):
    return [c for c in s.stub_calls() if "--no-cmd --idle-s=" in c]


def drain(s, secs=0.2):
    """Read and discard pty output so the shell never blocks on a full buffer."""
    import pexpect
    try:
        s.child.expect_exact("\0never\0", timeout=secs)
    except (pexpect.TIMEOUT, pexpect.EOF):
        pass


def wait_for(pred, secs=12.0, s=None):
    end = time.time() + secs
    while time.time() < end:
        if pred():
            return True
        if s is not None:
            drain(s)
        else:
            time.sleep(0.1)
    return False


def test_sleepy_appears_without_keypress(tmp_path):
    with Session(tmp_path, idle_s=IDLE, rc_extra=SWAP) as s:
        assert wait_for(lambda: any("--no-cmd --idle-s=%d" % IDLE in c for c in s.stub_calls()))
        s.child.sendline("print -r -- SEG=$GOBLIN_SEGMENT PLAIN=$GOBLIN_SEGMENT_PLAIN")
        s.child.expect(r"SEG=\[G:sleepy\] PLAIN=\(-_-\)")
        s.wait_prompt()


def test_trap_is_idempotent_and_shell_survives(tmp_path):
    with Session(tmp_path, idle_s=1, rc_extra=SWAP) as s:
        time.sleep(3.5)  # several TMOUT periods
        n = len([c for c in s.stub_calls() if "--no-cmd --idle-s=1" in c])
        assert n == 1
        s.child.sendline("print alive-$?")
        s.child.expect_exact("alive-0")
        s.wait_prompt()
        assert s.child.isalive()


def test_next_command_idle_s_counts_wait(tmp_path):
    with Session(tmp_path, idle_s=IDLE) as s:
        time.sleep(IDLE + 1.2)  # the trap redraws here; those markers are not a command prompt
        s.child.sendline("true")
        log = lambda: s.log.read_text().splitlines() if s.log.exists() else []
        ex = lambda: [x for x in log() if x.startswith("prompt") and "--exit=0" in x]
        assert wait_for(ex, s=s)
        c = ex()[-1]
        assert int(re.search(r"--idle-s=(\d+)", c).group(1)) >= IDLE


def test_time_inside_command_does_not_count(tmp_path):
    with Session(tmp_path, idle_s=60) as s:
        s.run("sleep 3")
        c = [x for x in s.stub_calls() if x.startswith("prompt") and "--exit=0" in x][-1]
        assert int(re.search(r"--idle-s=(\d+)", c).group(1)) < IDLE


def test_user_tmout_set_before_hook_means_no_trap(tmp_path):
    with Session(tmp_path, idle_s=IDLE, rc_before_hook="TMOUT=3600") as s:
        assert s.run("print -r -- T=$TMOUT F=${+functions[TRAPALRM]}").count("T=3600 F=0") >= 1
        time.sleep(IDLE + 1.5)
        assert idle_calls(s) == []


def test_user_trapalrm_before_hook_still_fires(tmp_path):
    flag = tmp_path / "user-trap.log"
    rc = 'TRAPALRM() { print -r -- fired >> "%s"; return 0 }\nTMOUT=1' % flag
    with Session(tmp_path, idle_s=IDLE, rc_before_hook=rc) as s:
        assert wait_for(lambda: flag.exists())
        assert s.run("print -r -- T=$TMOUT").count("T=") >= 1
        assert idle_calls(s) == []


def test_user_trap_alrm_builtin_is_respected(tmp_path):
    flag = tmp_path / "user-trap.log"
    rc = "trap 'print -r -- fired >> \"%s\"' ALRM\nTMOUT=1" % flag
    with Session(tmp_path, idle_s=IDLE, rc_before_hook=rc) as s:
        assert wait_for(lambda: flag.exists())
        assert idle_calls(s) == []


def test_trap_never_prints_and_returns_zero(tmp_path):
    with Session(tmp_path, idle_s=1) as s:
        time.sleep(2.5)
        s.child.sendline("TRAPALRM; print -r -- RC=$?")
        s.child.expect(r"RC=0")
        s.wait_prompt()
