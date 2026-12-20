"""T28a tester gaps: a latin-1 locale and an empty inherited GOBLIN_GREETED_TTY.

Reuses the pty helpers of test_greet.py. Every child is closed (killed and reaped) in a finally block.
"""
from __future__ import annotations

import subprocess

import pytest

from test_greet import GREET, IDS, SHELLS, pexpect, pgrep_leftovers, term

assert pexpect


def _has_locale(name):
    r = subprocess.run(["locale", "-a"], capture_output=True, text=True)
    return name in r.stdout.split()


@pytest.mark.skipif(not _has_locale("en_US.ISO8859-1"), reason="no latin-1 locale on this machine")
@pytest.mark.parametrize("shell,bash", SHELLS, ids=IDS)
def test_latin1_locale_greets_once_with_the_text_face(tmp_path, shell, bash):
    t = term(tmp_path, shell, bash, extra={"LANG": "en_US.ISO8859-1", "PYTHONUTF8": ""})
    try:
        assert t.first.count(GREET) == 1
        assert "Traceback" not in t.first and "Error" not in t.first
        assert "\ufffd" not in t.first and t.first.count("\n") <= 3     # the text face, plain ASCII
    finally:
        t.close()
    assert pgrep_leftovers(tmp_path) == []


@pytest.mark.parametrize("shell,bash", SHELLS, ids=IDS)
def test_empty_inherited_variable_still_greets(tmp_path, shell, bash):
    t = term(tmp_path, shell, bash, extra={"GOBLIN_GREETED_TTY": ""})
    try:
        assert t.first.count(GREET) == 1
    finally:
        t.close()
