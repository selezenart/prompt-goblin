"""pty tests for zsh live sleep (TMOUT / TRAPALRM). Stub goblin, small idle value, tolerant timing."""
from __future__ import annotations

import re
import shutil
import sys
import time
from pathlib import Path

import pytest

from shellpty import HOOKS, MARK, Session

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
        assert wait_for(lambda: bool(idle_calls(s)))
        s.child.sendline("print -r -- SEG=$GOBLIN_SEGMENT PLAIN=$GOBLIN_SEGMENT_PLAIN")
        s.child.expect(r"SEG=\[G:sleepy\] PLAIN=\(-_-\)")
        s.wait_prompt()


def test_trap_is_idempotent_and_shell_survives(tmp_path):
    with Session(tmp_path, idle_s=1, rc_extra=SWAP) as s:
        time.sleep(3.5)  # several TMOUT periods
        n = len(idle_calls(s))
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


def test_empty_enter_while_asleep_keeps_idle_clock(tmp_path):
    with Session(tmp_path, idle_s=IDLE, rc_extra=SWAP) as s:
        assert wait_for(lambda: bool(idle_calls(s)), s=s)   # visibly asleep now
        s.child.send("\r")
        drain(s, 0.5)                                       # the redraw MARK can be stale: do not trust it
        s.child.sendline("true")
        ex = lambda: [c for c in s.stub_calls() if c.startswith("prompt ") and "--exit=0" in c]
        assert wait_for(ex, s=s)
        pr = ex()[-1]
        assert int(re.search(r"--idle-s=(\d+)", pr).group(1)) >= IDLE, pr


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


RELOAD = 'source "%s"\n' % (HOOKS / "zsh.sh")


def test_resourcing_hook_keeps_live_sleep_on(tmp_path):
    """`source ~/.zshrc`: our own TMOUT/TRAPALRM from the first load are not the user's."""
    with Session(tmp_path, idle_s=IDLE, rc_extra=SWAP + RELOAD) as s:
        out = s.run("print -r -- LS=$GOBLIN_LIVE_SLEEP T=$TMOUT F=${+functions[TRAPALRM]}")
        assert "LS=on T=%d F=1" % IDLE in out
        assert wait_for(lambda: bool(idle_calls(s)), s=s)


def test_user_tmout_between_loads_means_off(tmp_path):
    with Session(tmp_path, idle_s=IDLE, rc_extra="TMOUT=3600\n" + RELOAD) as s:
        out = s.run("print -r -- LS=$GOBLIN_LIVE_SLEEP T=$TMOUT")
        assert "LS=off:user-tmout T=3600" in out


def test_user_trapalrm_replacing_ours_between_loads_means_off(tmp_path):
    with Session(tmp_path, idle_s=IDLE, rc_extra="TRAPALRM() { :; }\n" + RELOAD) as s:
        assert "LS=off:" in s.run("print -r -- LS=$GOBLIN_LIVE_SLEEP")


def _user_handler_case(tmp_path, rc_tpl):
    """Only the user's own ALRM handler (no TMOUT in the rc): ours must stay out, theirs must run."""
    flag = tmp_path / "user-trap.log"
    with Session(tmp_path, idle_s=IDLE, rc_before_hook=rc_tpl % flag) as s:
        out = s.run("print -r -- T=${+TMOUT} F=${+functions[TRAPALRM]}")
        assert "T=0" in out                       # we did not set TMOUT either
        s.child.sendline("print -r -- ready; kill -ALRM $$; sleep 0.5; print -r -- done")
        s.child.expect_exact("done")
        s.wait_prompt()
        assert wait_for(lambda: flag.exists(), s=s)
        time.sleep(IDLE + 1.5)
        assert idle_calls(s) == []


def test_user_trapalrm_function_only_is_respected(tmp_path):
    _user_handler_case(tmp_path, 'TRAPALRM() { print -r -- fired >> "%s"; return 0 }')


def test_user_trap_alrm_builtin_only_is_respected(tmp_path):
    _user_handler_case(tmp_path, "trap 'print -r -- fired >> \"%s\"' ALRM")


def test_user_tmout_only_is_respected(tmp_path):
    with Session(tmp_path, idle_s=IDLE, rc_before_hook="TMOUT=3600") as s:
        out = s.run("print -r -- T=$TMOUT F=${+functions[TRAPALRM]}")
        assert "T=3600 F=0" in out
        s.child.sendline("kill -ALRM $$; sleep 0.3; print -r -- done")
        s.child.expect_exact("done")
        s.wait_prompt()
        assert idle_calls(s) == []


def _state_dir(tmp_path):
    return tmp_path / "state" / "prompt-goblin"


def test_no_probe_file_left_behind_and_live_sleep_on(tmp_path):
    with Session(tmp_path, idle_s=IDLE) as s:
        assert "T=%d" % IDLE in s.run("print -r -- T=$TMOUT")
        d = _state_dir(tmp_path)
        assert d.is_dir() and (d.stat().st_mode & 0o777) == 0o700
        assert [p.name for p in d.glob(".alrm-probe-*")] == []


def test_planted_symlink_to_fifo_does_not_hang_and_live_sleep_stays_off(tmp_path):
    d = _state_dir(tmp_path)
    # Plant at exactly the name the hook will pick: same pid ($$) and a re-seeded RANDOM.
    rc = (
        'mkdir -p -m 700 "%s"\nmkfifo "%s/fifo"\n'
        "RANDOM=1; ln -s fifo \"%s/.alrm-probe-$$-$RANDOM\"; RANDOM=1"
    ) % (d, d, d)
    with Session(tmp_path, idle_s=IDLE, rc_before_hook=rc, timeout=15) as s:   # spawn reaches the prompt
        planted = list(d.glob(".alrm-probe-*"))
        assert len(planted) == 1 and planted[0].is_symlink()                  # we really hit the planted name
        assert "T=0" in s.run("print -r -- T=${+TMOUT}")                      # live sleep off
        time.sleep(IDLE + 1.5)
        assert idle_calls(s) == []


def test_hook_does_not_change_umask(tmp_path):
    with Session(tmp_path, idle_s=IDLE, rc_before_hook="umask 022") as s:
        assert "U=022" in s.run("print -r -- U=$(umask)")


def test_trap_never_prints_and_returns_zero(tmp_path):
    with Session(tmp_path, idle_s=1, rc_extra=SWAP) as s:
        assert wait_for(lambda: bool(idle_calls(s)), s=s)   # trap already fired once
        s.child.sendline("__goblin_asleep=; print -r -- BEGIN; TRAPALRM; print -r -- RC=$?")
        s.child.expect(r"BEGIN\r?\n(.*?)RC=0")
        assert s.child.match.group(1).strip() == ""         # nothing printed
        s.wait_prompt()


REAL = Path(sys.executable).parent / "goblin"


@pytest.mark.parametrize("minutes,later", [("0.05", None), ("0.05", "0.104")])
def test_sleepy_appears_for_fractional_idle_minutes(tmp_path, monkeypatch, minutes, later):
    """The trap must not depend on the baked integer: with idle_minutes raised to 0.104
    (6.24 s) after `goblin init`, the engine threshold is above the baked 3 and above the
    trap's firing time, yet sleepy still has to show."""
    baked = 3
    from prompt_goblin import config
    assert REAL.exists(), "goblin must be installed next to the interpreter: %s" % REAL
    for k, v in (("XDG_STATE_HOME", "state"), ("XDG_CONFIG_HOME", "config")):
        monkeypatch.setenv(k, str(tmp_path / v))
    cfgdir = tmp_path / "config" / "prompt-goblin"
    cfgdir.mkdir(parents=True)
    (cfgdir / "config.toml").write_text("idle_minutes = %s\n" % minutes)
    config.refresh_cache(force=True)
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "goblin").symlink_to(REAL)
    rc = 'eval "$(goblin init zsh)"\n'
    with Session(tmp_path, hook=False, with_stub=False, rc_extra=rc, env_extra={
            "PATH": "%s/bin:/usr/bin:/bin" % tmp_path}) as s:
        out = s.run("print -r -- IDLE=$__GOBLIN_IDLE_S T=$TMOUT")
        assert "IDLE=%d T=%d" % (baked, baked) in out                        # baked value rounded down
        if later:                                         # config changed after init
            (cfgdir / "config.toml").write_text("idle_minutes = %s\n" % later)
            config.refresh_cache(force=True)
        # Reading the variable is itself a command (it resets the face), so wait a whole
        # idle period first and retry a few times; no exact-second checks.
        seen = ""
        for _ in range(4):
            time.sleep(baked + 4)
            seen = s.run("print -r -- P=$GOBLIN_SEGMENT_PLAIN")
            if "- . -" in seen:
                break
        assert "- . -" in seen, seen
