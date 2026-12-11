"""Round 9 zsh hook fixes: re-load with a user ALRM trap, probe cleanup without a fork, 0700 parents."""
from __future__ import annotations

import os
import shutil
import stat

import pytest

from shellpty import HOOKS, Session

pytestmark = pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not installed")

IDLE = 300
RELOAD = 'source "%s"\n' % (HOOKS / "zsh.sh")


def test_user_alrm_trap_between_loads_is_reported_as_trap(tmp_path):
    with Session(tmp_path, idle_s=IDLE, rc_extra="trap 'true' ALRM\n" + RELOAD) as s:
        out = s.run("print -r -- LS=$GOBLIN_LIVE_SLEEP")
        assert "LS=off:user-alrm-trap" in out


def test_tmout_equal_to_ours_counts_as_ours_known_limit(tmp_path):
    """Known gap: a user TMOUT with exactly the goblin's idle value is indistinguishable from ours."""
    with Session(tmp_path, idle_s=IDLE, rc_before_hook="", rc_extra="unset TMOUT; unfunction TRAPALRM\nTMOUT=%d\n" % IDLE + RELOAD) as s:
        assert "LS=on" in s.run("print -r -- LS=$GOBLIN_LIVE_SLEEP")


def test_probe_cleanup_forks_no_rm(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir(parents=True, exist_ok=True)
    rmlog = tmp_path / "rm.log"
    fake = bindir / "rm"
    fake.write_text('#!/bin/sh\necho "$*" >> "%s"\nexec /bin/rm "$@"\n' % rmlog)
    fake.chmod(0o755)
    with Session(tmp_path, idle_s=IDLE) as s:
        assert "LS=on" in s.run("print -r -- LS=$GOBLIN_LIVE_SLEEP")
    assert not rmlog.exists()
    probes = list((tmp_path / "state" / "prompt-goblin").glob(".alrm-probe-*"))
    assert probes == []


def test_missing_state_parents_are_created_0700_existing_untouched(tmp_path):
    existing = tmp_path / "existing"
    existing.mkdir(mode=0o755)
    os.chmod(existing, 0o755)
    state = existing / "a" / "b"
    with Session(tmp_path, idle_s=IDLE, rc_before_hook="umask 022",
                 env_extra={"XDG_STATE_HOME": str(state)}) as s:
        assert "LS=on" in s.run("print -r -- LS=$GOBLIN_LIVE_SLEEP")
    mode = lambda p: stat.S_IMODE(p.stat().st_mode)
    assert mode(existing / "a") == 0o700
    assert mode(state) == 0o700
    assert mode(state / "prompt-goblin") == 0o700
    assert mode(existing) == 0o755


def test_user_tmout_between_loads_is_not_swallowed_by_our_trap(tmp_path):
    with Session(tmp_path, idle_s=IDLE, rc_extra="TMOUT=600\n" + RELOAD) as s:
        out = s.run("print -r -- LS=$GOBLIN_LIVE_SLEEP T=$TMOUT F=${+functions[TRAPALRM]}")
        assert "LS=off:user-tmout" in out and "T=600" in out and "F=0" in out


def test_unset_tmout_between_loads_leaves_no_stale_trap(tmp_path):
    with Session(tmp_path, idle_s=IDLE, rc_extra="unset TMOUT\n" + RELOAD) as s:
        assert "LS=on" in s.run("print -r -- LS=$GOBLIN_LIVE_SLEEP")
