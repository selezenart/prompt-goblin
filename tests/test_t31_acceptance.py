"""T31a acceptance gaps: the real goblin in a real zsh/bash pty, judged on what a user sees.

Covers what test_t31_live.py (stub goblin) does not: every mood's own loop from the real renderer, a long typed
command, one still goblin in screen plus scrollback, SIGHUP, the fallbacks (NO_COLOR, narrow) and bash.
Shells run isolated (own HOME/ZDOTDIR/XDG_*); no timing is asserted, children are reaped in finally.
"""
from __future__ import annotations

import os
import shutil
import signal
import stat
import subprocess
import time

import pytest

from goblin_bin import GOBLIN
from shellpty import MARK
from test_t29_redraw import make_env, set_state
from test_t31_live import Term, pexpect
from vtscreen import Screen

ZSH = shutil.which("zsh")
pytestmark = pytest.mark.skipif(ZSH is None, reason="zsh missing")


class SBScreen(Screen):
    """Screen that keeps the lines scrolled off the top."""

    def __init__(self, *a):
        super().__init__(*a)
        self.back = []
        self.fed = 0

    def feed(self, data):
        self.fed += len(data)
        super().feed(data)

    def _lf(self):
        if self.y == self.R - 1:
            self.back.append("".join(self.g[0]).rstrip())
        super()._lf()


def real(tmp, rows=24, cols=100, cfg=("redraw = true", "greet = true"), extra=None, nowake=False, pre="", post=""):
    """A Term whose goblin is the real one; nowake drops --wake so a stored mood shows as it is."""
    extra = dict(extra or {})
    if nowake:
        b = tmp / "wbin"
        b.mkdir(exist_ok=True)
        w = b / "goblin"
        w.write_text('#!/bin/sh\nfor a; do shift; [ "$a" = --wake ] || set -- "$@" "$a"; done\nexec "%s" "$@"\n' % GOBLIN)
        w.chmod(w.stat().st_mode | stat.S_IXUSR)
        extra["PATH"] = "%s:%s:/usr/bin:/bin:/usr/sbin:/sbin" % (b, GOBLIN.parent)
    env = make_env(tmp, None, None, extra)
    d = tmp / "config" / "prompt-goblin"
    d.mkdir(parents=True, exist_ok=True)
    (d / "config.toml").write_text("\n".join(cfg) + "\n")

    class Real(Term):
        def __init__(self):
            self.tmp, self.screen, self.eof = tmp, SBScreen(rows, cols), False
            self.log = tmp / "none.log"
            self.rc = tmp / "zdot" / ".zshrc"
            self.rc.write_text("PS1='%s'\nPROMPT_EOL_MARK=''\n%s\nset -u\nset -e\neval \"$(goblin init zsh)\"\nset +e\n%s\n"
                               % (MARK, pre, post))
            self.child = pexpect.spawn(ZSH, ["-d", "-i"], env=env, cwd=str(tmp / "work"), encoding="utf-8",
                                       dimensions=(rows, cols), timeout=20)
            self.child.delaybeforesend = 0.0

        def pictures(self):
            return "\n".join(self.screen.back + self.screen.lines()).count("mood      ")

    return Real()


@pytest.mark.parametrize("mood", ["ok", "happy", "love", "sad", "panic", "sleepy"])
def test_each_mood_moves_above_the_first_prompt(tmp_path, mood):
    set_state(tmp_path, mood, 0)
    with real(tmp_path, nowake=True) as t:
        t.wait_text("mood      %s" % mood)
        assert t.ticker()
        base = t.screen.fed                                            # a redraw is ~1.7 KB; colour-only steps
        t.wait(lambda: t.screen.fed - base >= 3500, "two redraws of the %s loop" % mood, timeout=15)
        t.wait(lambda: t.line().startswith(MARK), "prompt")


def test_long_command_while_it_moves_runs_intact_and_leaves_one_goblin(tmp_path):
    set_state(tmp_path, "ok", 0)
    body = "".join(chr(97 + i % 26) for i in range(150))
    cmd = "x=%s;echo n${#x}n;seq 1 60" % body
    with real(tmp_path) as t:
        t.wait_text("mood      ok")
        pid = t.ticker()
        t.send(cmd, slow=0.01)
        t.pump(0.3)
        rows = t.screen.lines()
        at = max(i for i, l in enumerate(rows) if l.startswith(MARK))
        shown = "".join(rows[at:t.screen.y + 1]).replace(" [G:ok]", "")
        assert shown.startswith(MARK + cmd[:90]) and shown.rstrip().endswith(cmd[-20:]), shown
        t.send("\r")
        t.wait(lambda: "60" in t.screen.lines(), "seq output")
        assert "n150n" in t.screen.back + t.screen.lines()
        assert t.gone(pid)
        t.wait_prompt()
        t.settle(0.5)
        assert t.pictures() == 1                                       # screen plus scrollback: one still goblin
        assert t.screen.back, "the goblin should have scrolled into the scrollback"


def test_real_two_line_prompt_with_rprompt_and_a_theme_precmd(tmp_path):
    pre = "PROMPT=$'top-line\\n%s'\nRPROMPT=RP" % MARK
    with real(tmp_path, pre=pre) as t:
        t.wait_text("mood      ok")
        t.wait_text("top-line")
        t.send("echo hi")
        t.wait(lambda: t.line().startswith(MARK + "echo hi") and t.line().endswith("RP"), "line with RPROMPT")
        t.send("\r")
        t.wait(lambda: "hi" in t.screen.lines(), "output")
        t.settle(0.4)
        assert t.pictures() == 1 and not t.kids()
    sub = tmp_path / "theme"
    for d in ("work", "zdot"):
        (sub / d).mkdir(parents=True)
    with real(sub, post="__t() { PROMPT='NEW> ' }\nadd-zsh-hook precmd __t") as t:
        t.wait_text("NEW> ")
        t.wait(lambda: not t.kids(), "the ticker gone at its next step", timeout=6)
        assert t.line().startswith("NEW>")                     # a theme that owns PROMPT: no goblin movement


def test_real_source_and_exec_while_it_moves(tmp_path):
    with real(tmp_path) as t:
        t.wait_text("mood      ok")
        t.send("source %s\r" % t.rc)
        t.settle(1.0)
        assert not t.kids()
        t.send("exec zsh -d -i\r")
        t.settle(1.0)
        t.run("echo ex$((1+1))", "ex2")
        t.settle(0.5)
        assert not t.kids()


def test_sighup_to_the_shell_leaves_nothing(tmp_path):
    with real(tmp_path) as t:
        t.wait_text("mood      ok")
        pid = t.ticker()
        os.kill(t.child.pid, signal.SIGHUP)
        end = time.time() + 5
        while time.time() < end and not t.gone(pid, 0.2):
            pass
        assert t.gone(pid, 0.5), "ticker survived SIGHUP"
        try:
            t.child.expect(pexpect.EOF, timeout=5)
        except pexpect.TIMEOUT:
            pytest.fail("shell survived SIGHUP")


def test_real_ctrl_c_empty_enter_and_resize_leave_no_ticker(tmp_path):
    for i, keys in enumerate(("x\x03", "\r", None)):
        sub = tmp_path / ("c%d" % i)
        for d in ("work", "zdot"):
            (sub / d).mkdir(parents=True)
        with real(sub) as t:
            t.wait_text("mood      ok")
            pid = t.ticker()
            if keys is None:
                t.child.setwinsize(24, 70)
                assert t.gone(pid, 4)
            else:
                t.send(keys)
                assert t.gone(pid)
            t.settle(0.4)
            assert not t.kids()
            t.run("echo q$((1+1))", "q2")
            assert t.pictures() == 1


@pytest.mark.parametrize("name,kw", [
    ("no_color", dict(extra={"NO_COLOR": "1"})),
    ("narrow", dict(cols=30)),
])
def test_no_color_or_narrow_still_greets_without_moving(tmp_path, name, kw):
    with real(tmp_path, **kw) as t:
        t.wait_text("mood")
        t.wait_prompt()
        t.settle(0.5)
        assert not t.kids() and not t.has("FRAME-")
        t.run("echo z$((1+1))", "z2")
        t.settle(1.0)                                                  # the prompt hook's own short jobs end
        ps = subprocess.run(["ps", "-o", "pid,command", "-p", ",".join(map(str, t.kids())) or "1"],
                            capture_output=True, text=True).stdout
        assert not t.kids(), ps


def test_greet_off_has_no_greeting_and_no_ticker(tmp_path):
    with real(tmp_path, cfg=("redraw = true", "greet = false")) as t:
        t.wait_prompt()
        t.settle(0.5)
        assert not t.kids() and not t.has("mood      ")


def test_bash_still_greets_once_and_starts_nothing(tmp_path):
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash missing")
    env = make_env(tmp_path, True, True)
    env["BASH_SILENCE_DEPRECATION_WARNING"] = "1"
    rc = tmp_path / "bashrc"
    rc.write_text("PS1='%s'\neval \"$(goblin init bash)\"\n" % MARK)
    child = pexpect.spawn(bash, ["--noprofile", "--rcfile", str(rc), "-i"], env=env, cwd=str(tmp_path / "work"),
                          encoding="utf-8", dimensions=(24, 100), timeout=20)
    try:
        child.expect("mood      ok")
        child.expect_exact(MARK)
        kids = subprocess.run(["pgrep", "-P", str(child.pid)], capture_output=True, text=True).stdout.split()
        assert kids == []
    finally:
        child.close(force=True)


def test_python39_live_renders_when_available(tmp_path):
    py = "/usr/bin/python3"
    if not os.path.exists(py) or subprocess.run([py, "-c", "import sys;sys.exit(sys.version_info[:2]!=(3,9))"]).returncode:
        pytest.skip("no Python 3.9")
    env = make_env(tmp_path)
    env.update({"PYTHONPATH": str(GOBLIN.parent.parent.parent / "src"), "PYTHONDONTWRITEBYTECODE": "1"})
    r = subprocess.run([py, "-I", "-c", "import sys;sys.path.insert(0,sys.argv[1]);from prompt_goblin import cli;"
                        "cli.main(['status','--brief','--wake','--live','--cols=100','--lines=40'])",
                        env["PYTHONPATH"]], env=env, capture_output=True, text=True, timeout=30, cwd=str(tmp_path / "work"))
    assert r.returncode == 0 and r.stdout.startswith("pglive "), r.stderr[-300:]
