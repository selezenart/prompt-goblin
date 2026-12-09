"""pty tests for the zsh hook, using the stub goblin (never the real CLI)."""
from __future__ import annotations

import shutil

import pytest

from shellpty import Session

pytestmark = pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not installed")


def test_segment_set_on_first_prompt(tmp_path):
    with Session(tmp_path, probe=True) as s:
        calls = s.stub_calls()
        assert calls[0] == "prompt --shell=zsh --no-cmd"
        out = s.run("print -r -- SEG=$GOBLIN_SEGMENT")
        assert "SEG=[G:ok]" in out


def test_false_sends_exit_1_and_probe_sees_status(tmp_path):
    with Session(tmp_path, probe=True) as s:
        s.run("false")
        calls = s.stub_calls()
        assert any(c.startswith("prompt ") and "--exit=1" in c for c in calls)
        assert any(c.startswith("record ") and "--exit=1" in c for c in calls)
        assert s.probe_lines()[-1] == "1 [[G:ok]]"


def test_empty_enter_makes_no_goblin_call(tmp_path):
    with Session(tmp_path) as s:
        s.stub_calls()
        before = s.stub_calls()
        s.enter()
        s.enter()
        assert s.stub_calls() == before


def test_user_precmd_and_preexec_still_run(tmp_path):
    rc = (
        'mypre() { print -r -- USERPRE >> "%s/u.log"; }\n'
        'myexec() { print -r -- USEREXEC >> "%s/u.log"; }\n'
        "autoload -Uz add-zsh-hook\n"
        "add-zsh-hook precmd mypre; add-zsh-hook preexec myexec\n"
    ) % (tmp_path, tmp_path)
    with Session(tmp_path, rc_before_hook=rc) as s:
        s.run("true")
        text = (tmp_path / "u.log").read_text()
        assert "USERPRE" in text and "USEREXEC" in text


def test_rprompt_prefix_not_duplicated(tmp_path):
    with Session(tmp_path, rc_extra="RPROMPT='R>'") as s:
        for _ in range(5):
            s.run("true")
        out = s.run("print -r -- RP=$RPROMPT")
        assert "RP=[G:ok] R>" in out
        assert out.count("[G:ok]") == 1


def test_placement_none_leaves_rprompt(tmp_path):
    with Session(tmp_path, placement="none", rc_extra="RPROMPT='R>'") as s:
        s.run("true")
        out = s.run("print -r -- RP=$RPROMPT")
        assert "RP=R>" in out
        assert "[G:ok]" not in out.replace("SEG", "")


def test_no_setopt_changes(tmp_path):
    with Session(tmp_path, hook=False) as s:
        before = s.run("setopt")
    with Session(tmp_path, hook=True) as s:
        after = s.run("setopt")
    assert before.split() == after.split()


def test_argv_privacy(tmp_path):
    with Session(tmp_path) as s:
        s.run("echo s3cr3t-arg && false")
        s.run("export TOKEN=s3cr3t-tok")
        log = "\n".join(s.stub_calls())
        assert "s3cr3t" not in log
        assert "--w1=echo" in log


def test_missing_goblin_defines_nothing(tmp_path):
    with Session(tmp_path, with_stub=False) as s:
        out = s.run("print -r -- F=${+functions[__goblin_precmd]} H=${GOBLIN_HOOK:-unset}")
        assert "F=0" in out and "H=unset" in out


def test_segment_plain_exported_to_children(tmp_path):
    with Session(tmp_path) as s:
        out = s.run("env | grep '^GOBLIN_SEGMENT_PLAIN='")
        assert "GOBLIN_SEGMENT_PLAIN=(o_o)" in out


def test_exit_127_sends_empty_words(tmp_path):
    with Session(tmp_path) as s:
        s.run("hunter2xyz")
        calls = s.stub_calls()
        assert "hunter2xyz" not in "\n".join(calls)
        rec = [c for c in calls if c.startswith("record ")][-1]
        pr = [c for c in calls if c.startswith("prompt ") and "--exit=127" in c][-1]
        for c in (rec, pr):
            assert "--w1= " in c + " " and "--w2=" in c
            assert "--w1=hunter" not in c


def test_rmrf_flag_passed(tmp_path):
    with Session(tmp_path) as s:
        s.run("rm -rf /nonexistent-goblin-test-dir")
        calls = s.stub_calls()
        assert any(c.startswith("prompt ") and "--rmrf" in c for c in calls)
