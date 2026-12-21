"""T31a: the greeting goblin moves until the first command (zsh only), design-t31.

Unit: `animate.steps`, `goblin status --brief --wake --live` (format, `%{ %}` wrapping, fallbacks).
Real zsh in a pty with a small VT screen model (vtscreen.py): the stub goblin answers `--live` with two frames
(FRAME-A, FRAME-B; durations from STUB_LIVE_D), the real goblin is used for the last cases. Shells read only the
rc file written here (zsh -d, own HOME/ZDOTDIR/XDG_*); no rc of the user. Tests wait for screen text, never a
fixed time; every child is exited or killed and reaped in a finally block.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time

import pytest

from goblin_bin import GOBLIN
from shellpty import HOOKS, MARK, install_stub
from test_t29_redraw import goblin as run_goblin, make_env, set_state
from vtscreen import Screen

pexpect = pytest.importorskip("pexpect")
ZSH = shutil.which("zsh")
pytestmark = pytest.mark.skipif(ZSH is None, reason="zsh missing")


# ---- unit: animate.steps and the renderer --------------------------------------------------------

def test_steps_loops_durations_and_eight_lines():
    from prompt_goblin import animate, sprites

    head = ["mood      ok (age 0)", "counters  commands=1 fails=0 commits=0 pets=0"]
    for mood, loop in animate.MOVES.items():
        st = animate.steps(mood, 256, head)
        assert [d for d, _l in st] == [n * 20 for n, *_ in loop]
        assert all(len(lines) == animate.HEIGHT for _d, lines in st)
        assert all("mood      ok" in lines[3] and "counters" in lines[4] for _d, lines in st)
    ok = animate.steps("ok", 256, head)
    assert [d for d, _l in ok] == [280, 20]
    assert ok[0][1] != ok[1][1]                                           # eyes open, then shut
    assert animate.steps("nothing", 256, head)[0][0] == 20                # unknown mood: one still step
    rows, right = animate.frame("ok", 256, 0)
    assert ok[0][1] == animate._lines(rows, right, head)
    assert animate._block(rows, right, head) == "".join(l + "\n" for l in ok[0][1])
    assert sprites.SIZE == 16


def live(tmp, cols=100, lines=30, env=None, cfg=None, mood=None):
    if mood:
        set_state(tmp, mood, 0)
    if cfg:
        d = tmp / "config" / "prompt-goblin"
        d.mkdir(parents=True, exist_ok=True)
        (d / "config.toml").write_text(cfg)
    e = make_env(tmp)
    e.update(env or {})
    return subprocess.run([str(GOBLIN), "status", "--brief", "--wake", "--live", "--cols=%d" % cols,
                           "--lines=%d" % lines], env=e, cwd=str(tmp / "work"), capture_output=True,
                          text=True, stdin=subprocess.DEVNULL, timeout=20)


def test_live_format_wrapping_and_wake(tmp_path):
    set_state(tmp_path, "sad", 3)
    r = live(tmp_path)
    out = r.stdout.split("\n")
    assert out.pop() == ""
    head = out[0].split()
    assert head[0] == "pglive" and int(head[1]) <= 100 and head[2:] == ["280", "20"]    # woken: ok
    assert len(out) == 1 + 8 * 2
    for row in out[1:]:
        stripped = re.sub(r"%\{.*?%\}", "", row)
        assert "\x1b" not in stripped                                  # every escape sits inside %{ %}
        assert "%" not in stripped.replace("%%", "")                   # and every literal % is doubled
    assert "mood      ok (age 0)" in out[4] and "counters  commands=" in out[5]
    assert "\u2584" in "".join(out)
    again = run_goblin(tmp_path, "status", "--brief")                  # the wake was saved
    assert "ok (age 0)" in again.stdout


def test_live_percent_in_text_is_doubled(tmp_path, monkeypatch, capsys):
    import prompt_goblin.cli as cli

    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setattr(cli.sys, "stdout", __import__("io").TextIOWrapper(__import__("io").BytesIO(), encoding="utf-8"))
    st = {"mood": "ok", "mood_age": 0}
    out = cli._live_output(st, ["100% sure", "b"], 100, 30).split("\n")
    assert out[0].startswith("pglive ") and len(out) == 1 + 16 + 1
    assert "100%% sure" in out[4] and "\x1b[K%}" in out[4]
    assert "100% sure" not in "".join(out)


@pytest.mark.parametrize("name,kw", [
    ("no_color", {"env": {"NO_COLOR": "1"}}),
    ("dumb", {"env": {"TERM": "dumb"}}),
    ("color_off", {"cfg": "color = false\n"}),
    ("too_narrow", {"cols": 30}),
    ("short_screen", {"lines": 13}),
    ("ascii_output", {"env": {"PYTHONUTF8": "0", "PYTHONIOENCODING": "ascii", "LC_ALL": "C", "LANG": "C"}}),
])
def test_live_prints_nothing_when_it_cannot_move(tmp_path, name, kw):
    r = live(tmp_path, **kw)
    assert r.stdout == "" and r.returncode == 0, r.stderr


def test_live_without_brief_or_with_a_pipe_changes_nothing_else(tmp_path):
    e = make_env(tmp_path)
    r = subprocess.run([str(GOBLIN), "status", "--live", "--cols=100", "--lines=30"], env=e,
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, cwd=str(tmp_path / "work"))
    assert "pglive" not in r.stdout and "mood      " in r.stdout


def test_wake_without_live_is_as_before(tmp_path):
    set_state(tmp_path, "sad", 2)
    r = run_goblin(tmp_path, "status", "--brief", "--wake")
    assert r.stdout.startswith("mood      ok (age 0)") and "pglive" not in r.stdout


# ---- real zsh in a pty -----------------------------------------------------------------------

WORK_FILES = ("a1", "a2")


class Term:
    """zsh -d -i with the hook sourced, the stub goblin on PATH, and a screen model."""

    def __init__(self, tmp, rows=24, cols=100, d="5 5", idle=30, pre="", post="", greet=True,
                 env=None, strict=False, stub=True, hook_wrap=None):
        self.tmp = tmp
        self.screen = Screen(rows, cols)
        self.log = tmp / "stub.log"
        e = make_env(tmp, None, None, {"PATH": "%s/bin:/usr/bin:/bin:/usr/sbin:/sbin" % tmp})
        e.update({"STUB_LOG": str(self.log), "TERM": "xterm-256color"})
        if d:
            e["STUB_LIVE_D"] = d
        e.update(env or {})
        if stub:
            install_stub(tmp / "bin")
        work = tmp / "work"
        for f in WORK_FILES:
            (work / f).write_text("")
        src = 'source "%s"' % (HOOKS / "zsh.sh")
        if hook_wrap:
            src = hook_wrap % src
        rc = ["PS1='%s'" % MARK, "PROMPT_EOL_MARK=''", pre,
              "set -u\nset -e" if strict else "",
              "__GOBLIN_IDLE_S=%d" % idle, "__GOBLIN_GREET=%s" % ("1" if greet else ""), src,
              "set +e" if strict else "", post]
        self.rc = tmp / "zdot" / ".zshrc"
        self.rc.write_text("\n".join(rc) + "\n")
        self.child = pexpect.spawn(ZSH, ["-d", "-i"], env=e, cwd=str(work), encoding="utf-8",
                                   dimensions=(rows, cols), timeout=20)
        self.child.delaybeforesend = 0.0
        self.eof = False

    # -- screen plumbing
    def pump(self, secs=0.02):
        end = time.time() + secs
        while True:
            try:
                self.screen.feed(self.child.read_nonblocking(65536, timeout=0.02))
            except pexpect.TIMEOUT:
                pass
            except pexpect.EOF:
                self.eof = True
                return
            if time.time() >= end:
                return

    def wait(self, pred, what="", timeout=10):
        end = time.time() + timeout
        while not pred():
            if time.time() > end or self.eof:
                raise AssertionError("timeout waiting for %s; screen:\n%s" % (what, self.screen.text()))
            self.pump()

    def line(self):
        """The cursor's row without the hook's RPROMPT segment."""
        return re.sub(r"\s+\[G:ok\]$", "", self.screen.cursor_line())

    def has(self, text):
        return text in self.screen.text()

    def wait_text(self, text, timeout=10):
        self.wait(lambda: self.has(text), repr(text), timeout)

    def frames(self):
        """(rows of the picture on screen, frame letter of the first one)."""
        rows = [l for l in self.screen.lines() if "FRAME-" in l]
        return len(rows), (rows[0].split()[0][-1] if rows else "")

    def wait_prompt(self):
        self.wait_text(MARK)

    def send(self, keys, slow=0.0):
        for k in keys:
            self.child.send(k)
            self.pump(slow)

    def run(self, line, expect):
        self.send(line + "\r")
        self.wait_text(expect)

    def kids(self):
        r = subprocess.run(["pgrep", "-P", str(self.child.pid)], capture_output=True, text=True)
        return [int(p) for p in r.stdout.split()]

    def ticker(self):
        k = self.kids()
        assert len(k) == 1, "children of the shell: %r" % k
        return k[0]

    def gone(self, pid, timeout=1.0):
        end = time.time() + timeout
        while True:
            try:
                os.kill(pid, 0)
            except OSError:
                return True
            if time.time() > end:
                return False
            self.pump()

    def start(self):
        self.wait_text("FRAME-")
        return self

    def alternates(self):
        """Wait for A, then B, then A again."""
        for want in "ABA":
            self.wait(lambda: self.frames()[1] == want, "frame " + want)

    def settle(self, secs=0.4):
        self.pump(secs)

    def close(self):
        try:
            self.child.sendcontrol("c")
            self.child.sendline("exit")
            self.child.expect(pexpect.EOF, timeout=5)
        except Exception:
            pass
        try:
            self.child.close(force=True)
        except OSError:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
        left = subprocess.run(["pgrep", "-P", str(self.child.pid)], capture_output=True, text=True).stdout.split()
        assert not left, "children left behind"
        assert not self.screen.hidden, "cursor left hidden"


def test_moves_while_idle_and_ends_with_the_shell(tmp_path):
    with Term(tmp_path) as t:
        t.start()
        t.alternates()
        assert t.frames()[0] == 8                                      # one picture, 8 rows
        pid = t.ticker()
        assert not t.screen.hidden
        t.child.sendline("exit")
        t.child.expect(pexpect.EOF, timeout=5)
        assert t.gone(pid)


def test_fast_typing_keeps_the_line_intact(tmp_path):
    typed = "echo abcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    with Term(tmp_path, d="3 3") as t:
        t.start()
        t.send(typed, slow=0.013)
        line = MARK + typed
        t.wait(lambda: t.line() == line, "the typed line")
        seen = set()
        for _ in range(15):                                            # frames keep changing under the line
            t.pump(0.02)
            seen.add(t.frames()[1])
            assert t.line() == line and t.screen.x == len(line)
        assert t.frames()[0] == 8
        t.send("\r")
        t.wait(lambda: typed[5:] in t.screen.lines(), "the command's output")
        t.wait_prompt()
        assert typed[5:] in t.screen.lines()
        assert t.frames()[0] == 8                                      # the still picture, no second one


def test_tab_list_stays(tmp_path):
    with Term(tmp_path) as t:
        t.start()
        t.send("ls a")
        t.wait(lambda: t.line() == MARK + "ls a", "line")
        t.send("\t")
        t.wait(lambda: any("a1" in l and "a2" in l for l in t.screen.lines()), "the list")
        t.settle(0.5)
        assert any("a1" in l and "a2" in l for l in t.screen.lines())
        assert t.line() == MARK + "ls a"
        t.send("\x15")


def test_menu_select_listing_stays(tmp_path):
    pre = ("zmodload zsh/complist\nzstyle ':completion:*' menu select\n"
           "autoload -Uz compinit; compinit -u -d \"$ZDOTDIR/zcd\"")
    with Term(tmp_path, pre=pre) as t:
        t.start()
        t.send("ls a")
        t.wait(lambda: t.line() == MARK + "ls a", "line")
        t.send("\t\t")
        t.wait(lambda: any("a1" in l and "a2" in l for l in t.screen.lines()), "the menu")
        t.settle(0.6)
        assert any("a1" in l and "a2" in l for l in t.screen.lines())
        t.send("\x03\x03")
        t.pump(0.3)


def test_ctrl_r_search_stays_intact(tmp_path):
    with Term(tmp_path) as t:
        t.start()
        t.send("\x12ec")
        t.wait_text("i-search")
        t.settle(0.5)
        assert any("i-search" in l and "ec" in l for l in t.screen.lines())
        t.send("\x07")                                                 # Ctrl-G ends the search; the goblin goes on
        t.wait(lambda: not t.has("i-search"), "search ended")
        t.alternates()
        assert t.frames()[0] == 8 and len(t.kids()) == 1


def test_ctrl_l_redraws_the_picture_at_the_top(tmp_path):
    with Term(tmp_path) as t:
        t.start()
        t.send("echo x")
        t.wait(lambda: t.line() == MARK + "echo x", "line")
        t.send("\x0c")
        t.wait(lambda: "FRAME-" in t.screen.lines()[0] and t.line() == MARK + "echo x", "redraw at the top")
        t.alternates()                                                 # and it keeps moving
        assert t.frames()[0] == 8
        assert t.line() == MARK + "echo x"


@pytest.mark.parametrize("keys,name", [("echo x\x03", "ctrl-c"), ("\r", "empty-enter"), ("echo x\r", "enter")])
def test_stop_on_ctrl_c_enter_and_empty_enter(tmp_path, keys, name):
    with Term(tmp_path) as t:
        t.start()
        pid = t.ticker()
        t.send(keys)
        assert t.gone(pid)
        if name == "enter":
            t.wait(lambda: "x" in t.screen.lines(), "the output")
        t.wait(lambda: sum(l.startswith(MARK.rstrip()) for l in t.screen.lines()) >= 2, "a new prompt")
        t.settle(0.4)
        assert t.frames()[0] == 8                                      # one picture stays, no second one
        t.run("echo ok$((1+1))", "ok2")
        assert t.frames()[0] == 8
        if name != "ctrl-c":
            assert t.frames()[1] == "A"                                # the still frame has the eyes open


def test_resize_still_when_it_fits_and_base_when_not(tmp_path):
    for cols, narrow in ((60, False), (12, True)):
        sub = tmp_path / ("c%d" % cols)
        sub.mkdir()
        (sub / "work").mkdir()
        (sub / "zdot").mkdir()
        with Term(sub) as t:
            t.start()
            pid = t.ticker()
            t.child.setwinsize(24, cols)
            assert t.gone(pid, 4)
            t.settle(0.2)
            t.run("echo ok$((1+1))", "ok2")
            assert not t.kids()
            if not narrow:
                assert t.frames()[0] == 8


def test_start_at_the_bottom_of_a_full_screen(tmp_path):
    with Term(tmp_path, pre="seq 1 200") as t:
        t.wait_text("FRAME-")
        t.alternates()
        assert t.screen.scrolled > 100 and t.frames()[0] == 8
        t.send("echo bottom")
        t.wait(lambda: t.line() == MARK + "echo bottom", "line")
        t.run("", "FRAME-")
        t.settle(0.3)
        assert t.frames()[0] == 8


def test_two_line_prompt_with_rprompt(tmp_path):
    pre = "PROMPT=$'top-line\\n%s'\nRPROMPT='RP'" % MARK
    with Term(tmp_path, pre=pre) as t:
        t.start()
        t.alternates()
        lines = t.screen.lines()
        first = next(i for i, l in enumerate(lines) if "FRAME-" in l)
        assert lines[first + 8] == "top-line" and lines[first + 9].startswith(MARK)
        t.send("echo hi")
        t.wait(lambda: t.line().startswith(MARK + "echo hi"), "line")
        t.settle(0.4)
        assert t.line().startswith(MARK + "echo hi") and t.line().endswith("RP")
        assert t.frames()[0] == 8


def test_strict_rc_set_u_and_set_e(tmp_path):
    with Term(tmp_path, strict=True, post="set -u") as t:
        t.start()
        t.alternates()
        t.send("echo strict")
        t.wait(lambda: t.line() == MARK + "echo strict", "line")
        t.send("\r")
        t.wait(lambda: "strict" in t.screen.lines(), "the output")
        t.wait_prompt()
        assert t.frames()[0] == 8 and not t.kids()


def test_other_zle_handlers_and_hooks_keep_working(tmp_path):
    post = ("exec {__uf}< <(sleep 2); zle -N __uh; __uh() { :; }; zle -F -w $__uf __uh\n"
            "__lf() { print -r -- LF >> \"$ZDOTDIR/lf.log\" }; autoload -Uz add-zle-hook-widget\n"
            "add-zle-hook-widget line-finish __lf\n"
            "zshexit() { print -r -- ZE >> \"$ZDOTDIR/lf.log\" }")
    with Term(tmp_path, post=post) as t:
        t.start()
        t.alternates()
        t.run("echo one", "one")
        t.wait_prompt()
        t.child.sendline("exit")
        t.child.expect(pexpect.EOF, timeout=5)
        log = (tmp_path / "zdot" / "lf.log").read_text().split()
        assert log.count("LF") >= 1 and "ZE" in log                    # the user's own hooks still ran


def test_up_line_or_beginning_search_survives_a_frame(tmp_path):
    post = ("autoload -Uz up-line-or-beginning-search; zle -N up-line-or-beginning-search\n"
            "bindkey '^[[A' up-line-or-beginning-search\n"
            "print -s 'echo alpha-one'; print -s 'echo beta'; print -s 'echo alpha-two'")
    with Term(tmp_path, post=post, d="3 3") as t:
        t.start()
        t.send("echo al")
        t.wait(lambda: t.line() == MARK + "echo al", "line")
        t.send("\x1b[A")
        t.wait(lambda: t.line() == MARK + "echo alpha-two", "first Up")
        t.alternates()                                                 # frames change between the two keys
        t.send("\x1b[A")
        t.wait(lambda: t.line() == MARK + "echo alpha-one", "second Up goes on to the older match")


def test_yank_pop_survives_a_frame(tmp_path):
    with Term(tmp_path, post="bindkey '^[y' yank-pop", d="3 3") as t:
        t.start()
        t.send("one\x17")                                              # kill "one"
        t.send("two\x17")                                              # kill "two"
        t.wait(lambda: t.line() == MARK.rstrip(), "line emptied")
        t.send("\x19")                                                 # yank: "two"
        t.wait(lambda: t.line() == MARK + "two", "yank")
        t.alternates()                                                 # a frame between yank and yank-pop
        t.send("\x1by")
        t.wait(lambda: t.line() == MARK + "one", "yank-pop cycles to the older kill")


def test_edited_prompt_does_not_leave_a_frozen_goblin(tmp_path):
    post = "__ed() { PROMPT=${PROMPT/PGMARK/QQMARK}; zle reset-prompt }\nzle -N __ed\nbindkey '^T' __ed"
    with Term(tmp_path, rows=60, post=post) as t:
        t.start()
        pid = t.ticker()
        t.send("\x14")
        t.wait_text("QQMARK> ")
        assert t.gone(pid, 3)
        for n in (1, 2):
            t.run("echo r%d$((1+1))" % n, "r%d2" % n)
            t.wait(lambda: t.line() == "QQMARK>", "the next prompt")
        t.settle(0.3)
        assert t.frames()[0] <= 8                                      # only the picture drawn before the edit


def test_prompt_changed_by_a_precmd_hook_leaves_it_alone(tmp_path):
    post = "__t() { PROMPT='NEW> ' }\nadd-zsh-hook precmd __t"
    with Term(tmp_path, post=post) as t:
        t.wait_text("NEW> ")
        t.wait(lambda: not t.kids(), "the ticker gone")
        t.settle(0.3)
        assert not t.has("FRAME-") and t.line() == "NEW>"
        t.run("echo q$((1+1))", "q2")
        t.wait(lambda: t.line() == "NEW>", "the next prompt")


def test_prompt_changed_while_it_moves_stops_it(tmp_path):
    post = "__chg() { PROMPT='CHG> '; zle reset-prompt }\nzle -N __chg\nbindkey '^T' __chg"
    with Term(tmp_path, post=post) as t:
        t.start()
        pid = t.ticker()
        t.send("\x14")
        t.wait_text("CHG> ")
        assert t.gone(pid, 3)
        t.settle(0.4)
        assert t.line() == "CHG>"
        assert not t.has("FRAME-")


def test_reload_and_exec_start_no_second_ticker(tmp_path):
    with Term(tmp_path) as t:
        t.start()
        t.send("source %s\r" % t.rc)
        t.wait(lambda: t.screen.lines().count(MARK.rstrip()) + sum(l.startswith(MARK.rstrip()) for l in t.screen.lines()) >= 2, "prompt")
        t.settle(0.5)
        assert not t.kids() and t.frames()[0] == 8
        t.send("exec zsh -d -i\r")
        t.settle(0.8)
        t.run("echo ex$((1+1))", "ex2")
        assert not t.kids() and t.frames()[0] == 8
        t.child.sendline("print -r -- LFD=${__goblin_lfd-unset}x")
        t.wait_text("LFD=x")


def test_deadline_ends_with_the_still_frame(tmp_path):
    with Term(tmp_path, idle=2) as t:
        t.start()
        pid = t.ticker()
        t.wait(lambda: t.gone(pid, 0.05), "the ticker's deadline", timeout=8)
        t.settle(0.3)
        assert t.frames() == (8, "A")                                  # still, eyes open
        t.run("echo late$((1+1))", "late2")
        assert t.frames()[0] == 8


def test_no_ticker_when_off_or_unavailable(tmp_path):
    cases = {
        "greet_off": dict(greet=False),
        "old_stub": dict(d=""),
        "stdout_not_a_tty": dict(hook_wrap="{ %s } >/dev/null"),
        "c_locale": dict(env={"LC_ALL": "C", "LANG": "C"}),
    }
    for name, kw in cases.items():
        sub = tmp_path / name
        for d in ("work", "zdot"):
            (sub / d).mkdir(parents=True)
        with Term(sub, **kw) as t:
            t.wait_prompt()
            t.run("echo n$((1+1))", "n2")
            assert not t.kids() and not t.has("FRAME-"), name
            calls = t.log.read_text().splitlines() if t.log.exists() else []
            status = [c for c in calls if c.startswith("status")]
            if name == "old_stub":                                     # asked for frames, got none: the still greeting
                assert status[0].startswith("status --brief --wake --live --cols=100 --lines=24")
                assert status[1] == "status --brief --wake"
            elif name == "c_locale":                                   # the half block is 3 columns there: still greeting
                assert status == ["status --brief --wake"], status
            else:
                assert status == [], (name, status)


def test_bash_keeps_the_still_greeting(tmp_path):
    out = run_goblin(tmp_path, "init", "bash", greet=True).stdout           # bash.sh is not touched by T31
    assert "command goblin status --brief --wake </dev/null" in out
    assert "--live" not in out and "zselect" not in out and "pglive" not in out
    zsh = run_goblin(tmp_path, "init", "zsh", greet=True).stdout
    assert "--live" in zsh


# ---- the real goblin in a pty ----------------------------------------------------------------

def real_term(tmp, rows=40, cols=100, redraw=True, extra=None):
    class Real(Term):
        def __init__(self):
            self.tmp = tmp
            self.screen = Screen(rows, cols)
            e = make_env(tmp, redraw, True, extra)
            for d in ("work", "zdot"):
                (tmp / d).mkdir(exist_ok=True)
            self.log = tmp / "none.log"
            self.rc = tmp / "zdot" / ".zshrc"
            self.rc.write_text("PS1='%s'\nPROMPT_EOL_MARK=''\nset -u\nset -e\neval \"$(goblin init zsh)\"\nset +e\n" % MARK)
            self.child = pexpect.spawn(ZSH, ["-d", "-i"], env=e, cwd=str(tmp / "work"), encoding="utf-8",
                                       dimensions=(rows, cols), timeout=20)
            self.child.delaybeforesend = 0.0
            self.eof = False
    return Real()


def test_real_goblin_moves_and_redraw_draws_no_second_picture(tmp_path):
    set_state(tmp_path, "sad", 2)
    with real_term(tmp_path) as t:
        t.wait_text("mood      ok")
        pid = t.ticker()
        shapes = set()
        for _ in range(60):                                            # the ok blink: eyes shut for 0.2 s of 3.0
            t.pump(0.1)
            shapes.add("".join(t.screen.lines()[:8]))
            if len(shapes) > 1:
                break
        assert len(shapes) > 1, "the picture never changed"
        t.wait(lambda: t.line().startswith(MARK), "prompt")
        t.send("true\r")
        assert t.gone(pid)
        t.wait(lambda: sum(l.startswith(MARK.rstrip()) for l in t.screen.lines()) >= 2, "next prompt")
        t.settle(0.5)
        assert t.screen.text().count("mood      ") == 1                 # the seed was ok: no second picture
        t.send("echo x\r")
        t.settle(0.5)
        assert t.screen.text().count("mood      ") == 1
    assert subprocess.run(["pgrep", "-f", str(tmp_path)], capture_output=True, text=True).stdout.split() in ([], [str(os.getpid())])
