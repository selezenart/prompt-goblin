"""T32a acceptance gaps: the real `goblin` in real zsh/bash in a pty, as a user sees it (tester round).

Adds to test_t32_transient.py: big outputs, stdin readers, `less`, an interrupted `sleep`, Ctrl-L, a git commit,
the real mood after pet/sleep, Up recall, the resize narrow-then-wide path at the real frame rate, and the bash
printed redraw with the real goblin. No exact timing; every shell is closed and reaped by `Term.__exit__`.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time

import pytest

from shellpty import MARK
from test_t32_transient import ZSH, Term, pexpect, real_term
from test_t29_redraw import make_env
from vtscreen import Screen

pytestmark = pytest.mark.skipif(ZSH is None, reason="zsh missing")

TOP = MARK.rstrip()


def goblin_rows(t):
    return [i for i, l in enumerate(t.screen.lines()) if "mood      " in l]


def settled(t):
    """The cursor is on a bare prompt and exactly one goblin sits right above it."""
    m = goblin_rows(t)
    return t.line() == TOP and len(m) == 1 and m[0] - 3 + 8 == t.screen.y


def prompt_ready(t, what):
    t.wait(lambda: settled(t), "prompt with its goblin after " + what, 20)


def test_real_long_session_one_goblin_per_prompt_with_the_right_mood(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    subprocess.run(["seq", "1", "500"], stdout=open(work / "long.txt", "w"), check=True)
    git = {"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": str(tmp_path / "home"),
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CEILING_DIRECTORIES": str(tmp_path)}
    subprocess.run("git init -q . && git config user.email ci-bot && git config user.name x && echo hi > f"
                   " && git add f", shell=True, cwd=str(work), env=git, check=True)
    with real_term(tmp_path, strict=False) as t:
        t.wait_text("mood      ok (age 0)")
        prompt_ready(t, "start")

        def run(cmd, expect, mood=None):
            t.send(cmd + "\r")
            t.wait_text(expect)
            prompt_ready(t, cmd)
            t.settle(0.2)
            assert settled(t), cmd
            if mood:
                assert "mood      %s " % mood in t.screen.lines()[goblin_rows(t)[0]], cmd

        run("echo one", "one")
        run("seq 1 30", "30")
        run("seq 1 200", "200")
        run("false", "sad", "sad")
        t.send("\x1b[A")                                               # Up: the last command, exact
        t.wait(lambda: t.line() == MARK + "false", "Up recall")
        t.send("\x15")
        run("goblin pet", "love", "love")
        run("git commit -qm hi", "mood")
        run("ls /nonexistent", "sad", "sad")
        t.send("for i in 1 2 3\rdo\recho L$i\rdone\r")
        t.wait_text("L3")
        prompt_ready(t, "the loop")
        t.send("cat\r")                                                # reads stdin
        t.settle(0.4)
        t.send("typed-in\r")
        t.wait_text("typed-in")
        t.send("\x04")
        prompt_ready(t, "cat")
        t.send("less long.txt\r")                                      # full-screen pager, then quit
        t.settle(0.8)
        t.send("Gq")
        prompt_ready(t, "less")
        t.send("sleep 5\r")
        t.settle(0.4)
        t.send("\x03")                                                 # an interrupted command keeps the mood
        prompt_ready(t, "sleep 5 + Ctrl-C")
        for _ in range(3):
            t.send("\r")                                               # empty Enters
            t.settle(0.3)
        prompt_ready(t, "empty Enters")
        t.send("\x0c")                                                 # Ctrl-L: the goblin moves to the top
        t.wait(lambda: goblin_rows(t) == [3] and t.line() == TOP, "Ctrl-L")
        run("goblin sleep", "mood", "sleepy")
        typed = "echo abcdefghijklmnopqrstuvwxyz 0123456789"
        t.send(typed, slow=0.01)
        t.wait(lambda: t.line() == MARK + typed, "the typed line, exact")
        t.send("\r")
        t.wait(lambda: t.has("abcdefghijklmnopqrstuvwxyz 0123456789"), "output")
        prompt_ready(t, "the typed line")
        t.send("\x1b[A\x1b[A")                                         # Up twice: the command before the typed one
        t.wait(lambda: t.line() == MARK + "goblin sleep", "Up Up recall")
        t.send("\x15")
        ev = t.screen.everything()
        assert t.screen.scrolled > 200
        assert not any(s in l for l in t.screen.scroll for s in ("mood      ", "counters  ", "\u2584"))
        assert ev.count("mood      ") == 1
        assert not re.search(r"\s{3,}\([^)]*\)[~!]?(\s*z)?$", ev, re.M)     # no small face anywhere
        assert len(t.kids()) == 1
        # Ctrl-C at the prompt (last, it leaves two goblins by design): the old one stays above the aborted line, still;
        # the new prompt has its own moving one; nothing of ours ran from a signal trap
        t.send("echo abc")
        t.wait(lambda: t.line() == MARK + "echo abc", "the typed line")
        t.send("\x03")
        t.wait(lambda: len(goblin_rows(t)) == 2 and t.line() == TOP and t.has("abc"), "the still goblin above the aborted line and a new one", 20)
        t.settle(0.4)
        assert t.screen.everything().count("mood      ") == 2 and len(t.kids()) == 1
        assert not any("mood      " in l for l in t.screen.scroll)


def test_real_resize_narrow_then_wide_at_the_real_frame_rate(tmp_path):
    with real_term(tmp_path, cols=120, strict=False) as t:
        t.wait(lambda: settled(t), "start", 20)
        t.child.setwinsize(24, 40)
        t.wait(lambda: not goblin_rows(t) and "(o . o)" in t.screen.text(), "the goblin dropped, small face back", 8)
        t.wait(lambda: not t.kids(), "the ticker stopped", 3)
        t.send("echo narrow\r")
        t.wait_text("narrow")
        t.wait(lambda: t.prompts() >= 2, "the narrow prompt")
        t.settle(0.4)
        assert not goblin_rows(t) and not t.kids()
        t.child.setwinsize(24, 120)
        t.send("echo wide\r")
        t.wait_text("wide")
        t.wait(lambda: settled(t), "the goblin is back", 20)
        assert t.screen.everything().count("mood      ") == 1
        t.wait(lambda: len(t.kids()) == 1, "one ticker (a short-lived precmd child may still be ending)", 3)


def test_real_bash_keeps_the_printed_redraw_and_starts_no_ticker(tmp_path):
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash missing")
    env = make_env(tmp_path, True, True, {"BASH_SILENCE_DEPRECATION_WARNING": "1"})
    rc = tmp_path / "bashrc"
    rc.write_text("PS1='%s '\neval \"$(goblin init bash)\"\n" % TOP)
    screen = Screen(24, 100)
    c = pexpect.spawn(bash, ["--noprofile", "--rcfile", str(rc), "-i"], env=env, cwd=str(tmp_path / "work"),
                      encoding="utf-8", dimensions=(24, 100), timeout=20)

    def pump(pred, what, timeout=15):
        end = time.time() + timeout
        while not pred():
            if time.time() > end:
                raise AssertionError("timeout waiting for %s:\n%s" % (what, "\n".join(screen.lines())))
            try:
                screen.feed(c.read_nonblocking(65536, timeout=0.05))
            except pexpect.TIMEOUT:
                pass
    try:
        pump(lambda: TOP in screen.text(), "the first prompt")
        c.send("false\r")
        pump(lambda: "mood      sad" in screen.text(), "the printed sad goblin")
        c.send("goblin pet\r")
        pump(lambda: "mood      love" in screen.text(), "the printed love goblin")
        pump(lambda: screen.cursor_line().rstrip().endswith(TOP), "the prompt after the pet")
        assert screen.everything().count("mood      ") == 3 and "(^ 3 ^)~ " + TOP in screen.cursor_line()
        assert subprocess.run(["pgrep", "-P", str(c.pid)], capture_output=True).stdout.split() == []
    finally:
        try:
            c.sendline("exit")
            c.expect(pexpect.EOF, timeout=5)
        except Exception:
            pass
        c.close(force=True)
