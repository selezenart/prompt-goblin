"""Round 10 (T23): re-loading the rc file must not stack goblin faces in RPROMPT (zsh) / PS1 (bash)."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from goblin_bin import GOBLIN, bash_bins
from shellpty import HOOKS, Session

ZSH = shutil.which("zsh")
USER = "USERTXT"
BP = 'source "%s"\n__bp_adjust_histcontrol() { :; }\n' % (HOOKS / "bash-preexec.sh")
BASH_PARAMS = [pytest.param(b, id=b or "bash") for b in bash_bins()]


def _prompt_state(s, shell, reload_line, times=2):
    """Run a failing command, re-load the hook in the running shell, run another, read the prompt back."""
    s.run("false")
    for _ in range(times):
        s.run(reload_line)
    s.run("false")
    # the user's PS1 ends in the prompt marker; rename it so expect_exact does not stop on our own echo
    var = "RPROMPT" if shell == "zsh" else "PS1//PGMARK>/END"
    s.child.sendline('echo "Q1[${%s}]Q2 Q3[$GOBLIN_SEGMENT]Q4"' % var)
    # the echoed command line still contains "$"; the real output never does
    s.child.expect(r"Q1\[([^$]*?)\]Q2 Q3\[([^$]*?)\]Q4", timeout=10)
    m = (s.child.match.group(1), s.child.match.group(2))
    s.wait_prompt()
    return m  # (prompt text, segment)


def _check(prompt, seg, shell):
    assert seg, "no goblin segment was produced"
    assert prompt.count(seg) == 1, "segment stacked: %r" % prompt
    assert prompt.count(USER) == 1, "user text lost or duplicated: %r" % prompt
    assert prompt == seg + " " + USER + ("" if shell == "zsh" else " END "), prompt


def _user_prompt(shell):
    return "RPROMPT='%s'\n" % USER if shell == "zsh" else "PS1='%s PGMARK> '\n" % USER


@pytest.mark.skipif(ZSH is None, reason="zsh not installed")
def test_zsh_sourcing_hook_three_times_keeps_one_face(tmp_path):
    src = 'source "%s"' % (HOOKS / "zsh.sh")
    with Session(tmp_path, rc_before_hook=_user_prompt("zsh")) as s:
        prompt, seg = _prompt_state(s, "zsh", src)
        _check(prompt, seg, "zsh")


@pytest.mark.skipif(ZSH is None, reason="zsh not installed")
def test_zsh_eval_goblin_init_three_times_keeps_one_face(tmp_path):
    rc = 'eval "$(goblin init zsh)"\n'
    env = {"PATH": "%s:/usr/bin:/bin:/usr/sbin:/sbin" % GOBLIN.parent}
    with Session(tmp_path, hook=False, with_stub=False, rc_before_hook=_user_prompt("zsh"),
                 rc_extra=rc, env_extra=env) as s:
        prompt, seg = _prompt_state(s, "zsh", 'eval "$(goblin init zsh)"')
        _check(prompt, seg, "zsh")


@pytest.mark.parametrize("bash", BASH_PARAMS)
def test_bash_sourcing_hook_three_times_keeps_one_face(tmp_path, monkeypatch, bash):
    if bash:
        monkeypatch.setenv("GOBLIN_TEST_BASH", bash)
    src = 'source "%s"' % (HOOKS / "bash.sh")
    with Session(tmp_path, shell="bash", rc_before_hook=BP + _user_prompt("bash"), rc_extra=src) as s:
        prompt, seg = _prompt_state(s, "bash", src)
        _check(prompt, seg, "bash")


@pytest.mark.parametrize("bash", BASH_PARAMS)
def test_bash_eval_goblin_init_three_times_keeps_one_face(tmp_path, monkeypatch, bash):
    if bash:
        monkeypatch.setenv("GOBLIN_TEST_BASH", bash)
    rc = 'eval "$(goblin init bash)"\n'
    env = {"PATH": "%s:/usr/bin:/bin:/usr/sbin:/sbin" % GOBLIN.parent}
    with Session(tmp_path, shell="bash", hook=False, with_stub=False, rc_before_hook=_user_prompt("bash"),
                 rc_extra=rc, env_extra=env) as s:
        prompt, seg = _prompt_state(s, "bash", 'eval "$(goblin init bash)"')
        _check(prompt, seg, "bash")
