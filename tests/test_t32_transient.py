"""T32a: the goblin above the current prompt, gone on Enter (zsh only), design-t32.

Unit: `goblin status --frames`, `goblin prompt --head`. Real zsh in a pty with a small VT screen model that also
records the scrollback (vtscreen.py): the stub goblin answers `--frames` with two 8-row frames per mood
(FRAME-A-<mood>, FRAME-B-<mood>; durations from STUB_FRAMES_D) and `--head` with fixed text. The real goblin is
used for the last cases. Shells read only the rc file written here (zsh -d, own HOME/ZDOTDIR/XDG_*, no user rc).
Tests wait for screen text, never a fixed time; every child is exited or killed and reaped in a finally block.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from goblin_bin import GOBLIN
from shellpty import HOOKS, MARK, install_stub
from test_t29_redraw import goblin as run_goblin, make_env, set_state
from vtscreen import Screen

pexpect = pytest.importorskip("pexpect")
ZSH = shutil.which("zsh")
pytestmark = pytest.mark.skipif(ZSH is None, reason="zsh missing")

HEAD = ["mood      ok (age 0)", "counters  commands=1 fails=0 commits=0 pets=0"]


# ---- unit: status --frames and prompt --head --------------------------------------------------

def frames(tmp, *args, cols=None, env=None, cfg=None):
    if cfg:
        d = tmp / "config" / "prompt-goblin"
        d.mkdir(parents=True, exist_ok=True)
        (d / "config.toml").write_text(cfg)
    e = make_env(tmp)
    e.update(env or {})
    return subprocess.run([str(GOBLIN), "status", "--frames", *args], env=e, cwd=str(tmp / "work"),
                          capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20)


def parse_frames(out):
    """{mood: (right, [durations], [[8 lines] per step])} and the header."""
    ol = out.split("\n")
    assert ol.pop() == ""
    head = ol[0].split()
    res, i = {}, 1
    while i < len(ol):
        h = ol[i].split()
        assert h[0] == "mood", ol[i]
        ds = [int(x) for x in h[3:]]
        res[h[1]] = (int(h[2]), ds, [ol[i + 1 + 8 * k:i + 9 + 8 * k] for k in range(len(ds))])
        i += 1 + 8 * len(ds)
    return head, res


def test_frames_format_six_moods_wrapping_pad_and_wake(tmp_path):
    from prompt_goblin import animate, sprites

    set_state(tmp_path, "sad", 3)
    r = frames(tmp_path, "--wake")
    head, res = parse_frames(r.stdout)
    assert head == ["pgframes", "1", str(sprites.SIZE + sprites.GAP)]
    assert list(res) == list(animate.MOVES)
    assert list(res)[:6] == ["ok", "happy", "love", "sad", "panic", "sleepy"]
    assert all(m.startswith("glance_") for m in list(res)[6:])         # T35
    for mood, (right, ds, steps) in res.items():
        loop = animate.MOVES[mood]
        assert right == max(m[3] for m in loop)
        assert ds == [n * 20 for n, *_ in loop]
        for k, rows in enumerate(steps):
            assert len(rows) == 8
            for row in rows:
                stripped = re.sub(r"%\{.*?%\}", "", row)
                assert "\x1b" not in stripped                          # every escape sits inside %{ %}
                assert "%" not in stripped.replace("%%", "")           # and every literal % is doubled
            # rows 4 and 5 end with the pad that the text follows: GAP - (this step's shift) spaces after the clear-to-end
            for i in (3, 4):
                assert rows[i].endswith("\x1b[K%}" + " " * (sprites.GAP - loop[k][3])), (mood, i)
            for i in (0, 1, 2, 5, 6, 7):
                assert rows[i].endswith("\x1b[K%}")
    assert "\u2584" in r.stdout
    assert "ok (age 0)" in run_goblin(tmp_path, "status", "--brief").stdout      # the wake was saved


def test_frames_without_wake_leaves_the_mood(tmp_path):
    set_state(tmp_path, "sad", 3)
    assert frames(tmp_path).stdout.startswith("pgframes 1 18\n")
    assert "sad (age 3)" in run_goblin(tmp_path, "status", "--brief").stdout


@pytest.mark.parametrize("name,kw", [
    ("no_color", {"env": {"NO_COLOR": "1"}}),
    ("dumb", {"env": {"TERM": "dumb"}}),
    ("color_off", {"cfg": "color = false\n"}),
    ("ascii_output", {"env": {"PYTHONUTF8": "0", "PYTHONIOENCODING": "ascii", "LC_ALL": "C", "LANG": "C"}}),
])
def test_frames_prints_nothing_when_it_cannot_be_drawn(tmp_path, name, kw):
    r = frames(tmp_path, **kw)
    assert r.stdout == "" and r.returncode == 0, r.stderr


def test_frames_replaces_live_and_other_status_output_is_as_before(tmp_path):
    r = run_goblin(tmp_path, "status", "--live", "--brief")
    assert "pglive" not in r.stdout and "pgframes" not in r.stdout
    plain = run_goblin(tmp_path, "status")
    assert plain.stdout.startswith("mood      ") and "pgframes" not in plain.stdout


def test_wake_without_frames_or_brief_changes_nothing(tmp_path):
    set_state(tmp_path, "sad", 2)
    run_goblin(tmp_path, "status", "--wake")
    assert "sad (age 2)" in run_goblin(tmp_path, "status", "--brief").stdout


def test_prompt_head_adds_lines_four_to_six_only_with_the_flag(tmp_path):
    set_state(tmp_path, "sad", 1)
    plain = run_goblin(tmp_path, "prompt", "--shell=zsh", "--no-cmd").stdout
    mood_line = run_goblin(tmp_path, "prompt", "--shell=zsh", "--no-cmd", "--mood-line").stdout
    out = run_goblin(tmp_path, "prompt", "--shell=zsh", "--no-cmd", "--head").stdout
    assert plain.count("\n") == 1 and mood_line == plain + "\nsad"
    lines = out.split("\n")
    assert lines[:3] == mood_line.split("\n") and len(lines) == 6
    assert lines[3] == "" and lines[4] == "mood      sad (age 1)"
    assert lines[5] == "counters  commands=0 fails=0 commits=0 pets=1"       # the pet in set_state counted


def test_prompt_head_badge_alone_and_text_as_saved_by_this_prompt(tmp_path):
    out = run_goblin(tmp_path, "prompt", "--shell=zsh", "--exit=1", "--w1=false", "--head", "--idle-s=0").stdout
    lines = out.split("\n")
    assert lines[3] == "\x1b[31m".join(["%{", "%}"]) + "[1]" + "%{\x1b[0m%}" and "[1]" in lines[0]
    assert lines[2] == "sad" and lines[4] == "mood      sad (age 0)"
    assert lines[5] == "counters  commands=1 fails=1 commits=0 pets=0"         # this command is counted
    no_color = run_goblin(tmp_path, "prompt", "--shell=zsh", "--exit=2", "--w1=false", "--head", "--idle-s=0",
                          extra={"NO_COLOR": "1"}).stdout.split("\n")
    assert no_color[3] == "[2]"
    bash = run_goblin(tmp_path, "prompt", "--shell=bash", "--exit=3", "--w1=false", "--head", "--idle-s=0").stdout
    assert bash.split("\n")[3].startswith("\\[")


def test_prompt_without_head_is_unchanged_with_the_old_flags(tmp_path):
    base = run_goblin(tmp_path, "prompt", "--shell=zsh", "--exit=1", "--w1=false", "--idle-s=0").stdout
    assert base.count("\n") == 1
    again = run_goblin(tmp_path, "prompt", "--shell=zsh", "--exit=0", "--w1=ls", "--idle-s=0", "--mood-line").stdout
    assert again.count("\n") == 2


# ---- real zsh in a pty -----------------------------------------------------------------------

WORK_FILES = ("a1", "a2")
FACE = "[G:ok]"                                                       # the stub's small face
SHOWN = "FRAME-"


class Term:
    """zsh -d -i with the hook sourced, the stub goblin on PATH, and a screen model with scrollback."""

    def __init__(self, tmp, rows=24, cols=100, d="5 5", idle=30, pre="", post="", greet=False, redraw=True,
                 env=None, strict=False, stub=True, hook_wrap=None, placement="default"):
        self.tmp = tmp
        self.screen = Screen(rows, cols)
        self.log = tmp / "stub.log"
        for sub in ("work", "zdot", "home"):
            (tmp / sub).mkdir(exist_ok=True)
        e = make_env(tmp, None, None, {"PATH": "%s/bin:/usr/bin:/bin:/usr/sbin:/sbin" % tmp})
        e.update({"STUB_LOG": str(self.log), "TERM": "xterm-256color"})
        if d:
            e["STUB_FRAMES_D"] = d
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
              "__GOBLIN_IDLE_S=%d" % idle, "__GOBLIN_PLACEMENT=%s" % placement,
              "__GOBLIN_GREET=%s" % ("1" if greet else ""), "__GOBLIN_REDRAW=%s" % ("1" if redraw else ""), src,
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
        """The cursor's row without the hook's RPROMPT segment (the small face or the badge)."""
        return re.sub(r"\s+(\[G:ok\]|\[\d+\])$", "", self.screen.cursor_line())

    def has(self, text):
        return text in self.screen.text()

    def wait_text(self, text, timeout=10):
        self.wait(lambda: self.has(text), repr(text), timeout)

    def rows(self):
        """Screen lines that belong to a goblin picture."""
        return [l for l in self.screen.lines() if SHOWN in l]

    def count(self):
        return len(self.rows())

    def shown(self):
        return self.count() == 8

    def newest_letter(self):
        """Frame letter of the newest goblin on screen (the last 8 rows): the one above the current prompt."""
        r = self.rows()[-8:]
        return r[0].split()[0].split("-")[1] if r else ""

    def newest_alternates(self):
        for want in "ABA":
            self.wait(lambda: self.newest_letter() == want, "newest frame " + want)

    def letter(self):
        r = self.rows()
        return r[0].split()[0].split("-")[1] if r else ""

    def mood(self):
        r = self.rows()
        return r[0].split()[0].split("-")[2] if r else ""

    def anywhere(self, text):
        return text in self.screen.everything()

    def prompts(self):
        return sum(l.startswith(MARK.rstrip()) for l in self.screen.lines())

    def wait_prompt(self):
        self.wait_text(MARK.rstrip())

    def send(self, keys, slow=0.0):
        for k in keys:
            self.child.send(k)
            self.pump(slow)

    def press(self, key, done, what="the key's effect"):
        """Send `key` once and wait for `done()`. Never pressed again: a lost key must show."""
        self.send(key)
        self.wait(done, what, 5)

    def press_lossy(self, key, done, what="the key's effect"):
        """For Ctrl-C that ends a search or a menu: a key that lands in the ticker's own `zle -F` handler is lost (a known,
        rare limit, see the README). Press once more after 1.5 s, once; `self.lost` counts how often that was needed."""
        self.send(key)
        if not self.holds(done, 1.5):
            self.lost = getattr(self, "lost", 0) + 1
            self.send(key)
            assert self.holds(done, 5), "timeout waiting for %s; screen:\n%s" % (what, self.screen.text())

    def holds(self, done, timeout, secs=0.3):
        """True once `done()` stays true for `secs`. A redraw clears the search line for a moment, so one look is not enough:
        a lost Ctrl-C then looked like a search that had ended."""
        end = time.time() + timeout
        since = None
        while time.time() < end:
            self.pump()
            if not done():
                since = None
            elif since is None:
                since = time.time()
            elif time.time() - since >= secs:
                return True
        return False

    def abort(self, text, key="\x03"):
        """Type `text`, wait until it is on the line, then send the key (the tty drops unread input at a signal)."""
        self.send(text)
        self.wait(lambda: self.line() == MARK + text, "the typed text before the key")
        self.press(key, lambda: self.line() != MARK + text, "the line aborted by %r" % key)

    def run(self, line, expect):
        """Type a line, Enter, wait for its output and the next prompt with a goblin above it."""
        self.send(line + "\r")
        self.wait_text(expect)
        self.wait(lambda: self.shown() and self.line() == MARK.rstrip(), "the next prompt with its goblin")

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
        self.wait_text(SHOWN)
        return self

    def alternates(self):
        """Wait for A, then B, then A again."""
        for want in "ABA":
            self.wait(lambda: self.letter() == want, "frame " + want)

    def settle(self, secs=0.25):
        self.pump(secs)

    def calls(self, kind=None):
        c = self.log.read_text().splitlines() if self.log.exists() else []
        return [x for x in c if kind is None or x.startswith(kind)]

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
        assert getattr(self, "lost", 0) <= 1, "Ctrl-C was lost %d times (press_lossy)" % self.lost
        left = subprocess.run(["pgrep", "-P", str(self.child.pid)], capture_output=True, text=True).stdout.split()
        assert not left, "children left behind"
        assert not self.screen.hidden, "cursor left hidden"


def test_goblin_moves_above_the_first_prompt_and_ends_with_the_shell(tmp_path):
    with Term(tmp_path) as t:
        t.start()
        t.alternates()
        assert t.count() == 8 and t.mood() == "ok"
        pid = t.ticker()
        assert t.rows()[3].endswith("mood      ok (age 0)") or "mood      ok (age 0)" in t.rows()[3]
        t.child.sendline("exit")
        t.child.expect(pexpect.EOF, timeout=5)
        assert t.gone(pid)


def prompt_lines(t):
    return [l for l in t.screen.lines() if l.startswith(MARK.rstrip())]


def test_many_commands_one_goblin_none_in_scrollback_no_small_face(tmp_path):
    with Term(tmp_path, d="40 40") as t:
        t.start()
        t.run("echo one$((1+1))", "one2")
        t.run("false; echo two$((1+1))", "two2")
        t.send("\r")                                                   # empty Enter
        t.wait(lambda: t.count() == 8 and len(prompt_lines(t)) >= 3, "prompt after the empty Enter")
        t.send("for i in 1 2 3\rdo\recho L$i\rdone\r")                 # a multi-line command: PS2 lines
        t.wait_text("L3")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "prompt after the loop")
        t.run("seq 1 40", "40")                                        # pushes lines into the scrollback
        for n in range(6):
            t.run("echo n%d$((1+1))" % n, "n%d2" % n)
        assert t.screen.scrolled > 20                                  # lines did leave the screen
        everything = t.screen.everything()
        assert t.count() == 8 and everything.count("mood      ") == 1   # exactly one goblin, none in the scrollback
        assert SHOWN not in "\n".join(t.screen.scroll)
        assert FACE not in everything                                  # no small face beside or after anything
        assert len(t.kids()) == 1
        t.abort("echo abc")                                            # Ctrl-C at the prompt: the old goblin is wiped
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and t.has("abc"), "prompt after Ctrl-C")
        t.newest_alternates()                                          # and the new one moves
        assert t.screen.everything().count("mood      ") == 1 and len(t.kids()) == 1        # the cancelled line stays
        assert SHOWN not in "\n".join(t.screen.scroll) and FACE not in t.screen.everything()
        calls = t.calls("prompt")
        assert all(c.endswith("--head") for c in calls) and not t.calls("status --brief")


@pytest.mark.parametrize("how", ["trap", "function"])
def test_ctrl_c_with_the_users_own_int_handler(tmp_path, how):
    pre = ("trap 'print -r -- INT >> $ZDOTDIR/int.log' INT" if how == "trap"
           else "TRAPINT() { print -r -- INT >> $ZDOTDIR/int.log; return $(( 128 + $1 )) }")
    with Term(tmp_path, pre=pre) as t:
        t.start()
        t.send("echo x")
        t.wait(lambda: t.line() == MARK + "echo x", "typed")
        t.send("\x03")
        t.wait(lambda: (tmp_path / "zdot" / "int.log").exists(), "the user's handler")
        if how == "function":                                          # returns 128+sig: the line is aborted
            t.wait(lambda: t.line() == MARK.rstrip() and t.has("echo x"), "a new prompt")
        else:                                                          # a plain trap swallows Ctrl-C: zsh's own rule
            t.send("\x15")
        t.settle(0.4)
        t.send("[[ ${functions[TRAPINT]-} == *lfini\"\"sh* ]] && print Y$((1+1)) || print N$((1+1))\r")
        t.wait_text("N2")
        assert not t.has("Y2")                                         # ours was not installed over theirs
        assert (tmp_path / "zdot" / "int.log").exists()                # the user's handler ran
        t.send("echo ok$((1+1))\r")                                    # the goblin of the aborted line stays (documented)
        t.wait_text("ok2")
        t.wait(lambda: t.prompts() >= 2 and t.count() in (8, 16) and t.line() == MARK.rstrip(), "the next prompt")
        assert len(t.kids()) == 1


def test_short_window_narrow_window_and_no_stub_frames_keep_the_small_face(tmp_path):
    cases = {"short": dict(rows=12), "narrow": dict(cols=40), "old_stub": dict(d="")}
    for name, kw in cases.items():
        sub = tmp_path / name
        sub.mkdir()
        with Term(sub, **kw) as t:
            t.wait(lambda: FACE in t.screen.text(), "the small face")
            t.send("echo n$((1+1))\r")
            t.wait_text("n2")
            t.wait(lambda: t.prompts() >= 2, "the next prompt")
            t.settle(0.2)
            assert t.count() == 0 and not t.kids(), name
            assert FACE in t.screen.lines()[t.screen.y]                # the small face stays as before
            if name == "old_stub":
                assert t.calls("status") == ["status --frames"] and not [c for c in t.calls("prompt") if "--head" in c]


def test_badge_sits_alone_in_rprompt_only_while_the_goblin_shows(tmp_path):
    with Term(tmp_path, env={"STUB_BADGE": "[2]"}) as t:
        t.start()
        t.run("echo b$((1+1))", "b2")
        t.settle(0.3)
        cur = t.screen.cursor_line()
        assert cur.startswith(MARK.rstrip()) and cur.endswith("[2]") and FACE not in t.screen.everything()
        assert [l for l in t.screen.lines() if "[2]" in l] == [cur]    # not on finished lines
        t.send("echo typed")
        t.wait(lambda: t.line() == MARK + "echo typed", "typed")
        assert t.screen.cursor_line().endswith("[2]")


def test_two_line_prompt_with_rprompt(tmp_path):
    pre = "PROMPT=$'top-line\\n%s'\nRPROMPT='RP'" % MARK
    with Term(tmp_path, pre=pre) as t:
        t.start()
        t.alternates()
        lines = t.screen.lines()
        first = next(i for i, l in enumerate(lines) if SHOWN in l)
        assert lines[first + 8] == "top-line" and lines[first + 9].startswith(MARK)
        t.send("echo hi")
        t.wait(lambda: t.line().startswith(MARK + "echo hi"), "line")
        t.settle(0.4)
        assert t.line().startswith(MARK + "echo hi") and t.screen.cursor_line().endswith("RP")
        t.send("\r")
        t.wait(lambda: t.count() == 8 and t.screen.everything().count("top-line") == 2, "the next prompt")
        assert t.screen.everything().count("mood      ") == 1
        assert FACE not in t.screen.everything()


def test_strict_rc_set_u_and_set_e(tmp_path):
    with Term(tmp_path, strict=True, post="set -u", greet=True, env={"STUB_BADGE": "[1]"}, d="40 40") as t:
        t.start()
        t.alternates()
        t.send("echo strict")
        t.wait(lambda: t.line() == MARK + "echo strict", "line")
        t.send("\r")
        t.wait(lambda: "strict" in t.screen.lines(), "the output")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "next prompt")
        t.abort("echo c")
        t.wait(lambda: t.count() == 8 and t.has("echo c"), "after Ctrl-C")
        # not in the same instant: an Enter already queued when precmd runs is echoed by the tty (one extra row) before the
        # wipe measures, so the wipe is one row off (README: known limit)
        t.settle(0.3)
        t.send("\r")
        t.wait(lambda: t.count() == 8 and t.prompts() >= 4, "after an empty Enter")
        assert not t.anywhere("not set") and not t.anywhere("parameter") and len(t.kids()) == 1


def test_users_own_zle_handlers_and_hooks_keep_working(tmp_path):
    post = ("exec {__uf}< <(sleep 2); zle -N __uh; __uh() { :; }; zle -F -w $__uf __uh\n"
            "__lf() { print -r -- LF >> \"$ZDOTDIR/lf.log\" }; autoload -Uz add-zle-hook-widget\n"
            "add-zle-hook-widget line-finish __lf\n"
            "zshexit() { print -r -- ZE >> \"$ZDOTDIR/lf.log\" }")
    with Term(tmp_path, post=post) as t:
        t.start()
        t.alternates()
        t.run("echo one", "one")
        t.child.sendline("exit")
        t.child.expect(pexpect.EOF, timeout=5)
        log = (tmp_path / "zdot" / "lf.log").read_text().split()
        assert log.count("LF") >= 1 and "ZE" in log                    # the user's own hooks still ran


def test_edited_prompt_does_not_leave_a_frozen_goblin(tmp_path):
    post = "__ed() { PROMPT=${PROMPT/PGMARK/QQMARK}; zle reset-prompt }\nzle -N __ed\nbindkey '^T' __ed"
    with Term(tmp_path, rows=60, post=post) as t:
        t.start()
        pid = t.ticker()
        t.send("\x14")
        t.wait_text("QQMARK> ")
        assert t.gone(pid, 3)
        t.settle(0.3)
        assert t.count() == 0                                          # our frame is cut out, nothing frozen
        for n in (1, 2):
            t.send("echo r%d$((1+1))\r" % n)
            t.wait_text("r%d2" % n)
            t.wait(lambda: t.line() == "QQMARK>", "the next prompt")
        t.wait(lambda: t.count() == 8, "the goblin is back, once")
        assert len(t.kids()) == 1


# ---- the real goblin in a pty ----------------------------------------------------------------


# ---- review round 1: PROMPT edited by others, wrapped lines, Ctrl-G, jobs, failing hooks, Ctrl-C in a search ------


def test_prompt_changed_while_it_moves_stops_it(tmp_path):
    post = "__chg() { PROMPT='CHG> '; zle reset-prompt }\nzle -N __chg\nbindkey '^T' __chg"
    with Term(tmp_path, post=post) as t:
        t.start()
        pid = t.ticker()
        t.send("\x14")
        t.wait_text("CHG> ")
        assert t.gone(pid, 3)
        t.settle(0.4)
        assert t.line() == "CHG>" and t.count() == 0


def test_themes_p10k_starship_and_placement_none_keep_the_small_face(tmp_path):
    cases = {"p10k": dict(pre="_p9k_precmd() { :; }"), "starship": dict(pre="starship_precmd() { :; }"),
             "none": dict(placement="none")}
    for name, kw in cases.items():
        sub = tmp_path / name
        sub.mkdir()
        with Term(sub, **kw) as t:
            t.wait_prompt()
            t.send("echo n$((1+1))\r")
            t.wait_text("n2")
            t.wait(lambda: t.prompts() >= 2, "the next prompt")
            t.settle(0.2)
            assert t.count() == 0 and not t.kids() and not t.calls("status"), name
            assert not [c for c in t.calls("prompt") if "--head" in c], name
            assert (name == "none") or FACE in t.screen.text(), name


def test_a_theme_precmd_added_after_ours_turns_the_goblin_off_after_one_prompt(tmp_path):
    post = "__t() { PROMPT='NEW> ' }\nadd-zsh-hook precmd __t"
    with Term(tmp_path, post=post) as t:
        t.wait_text("NEW> ")
        t.wait(lambda: not t.kids(), "the ticker gone")
        t.settle(0.3)
        assert t.count() == 0 and t.line() == "NEW>"
        t.send("echo q$((1+1))\r")
        t.wait_text("q2")
        t.wait(lambda: sum(l.startswith("NEW>") for l in t.screen.lines()) >= 2 and t.screen.lines()[t.screen.y].startswith("NEW>"), "the next prompt")
        prompts = t.calls("prompt")
        assert "--head" in prompts[0] and "--head" not in prompts[-1]  # asked once, then the old way
        assert not t.kids() and t.count() == 0 and FACE in t.screen.text()


def test_key_off_asks_for_no_frames_starts_no_ticker_and_prints_as_today(tmp_path):
    with Term(tmp_path, redraw=False, greet=False) as t:
        t.wait(lambda: FACE in t.screen.text(), "the small face")
        t.send("echo k$((1+1))\r")
        t.wait_text("k2")
        t.wait(lambda: t.prompts() >= 2, "the next prompt")
        t.settle(0.3)
        assert t.calls("status") == [] and not t.kids() and t.count() == 0
        assert all(" --head" not in c and "--mood-line" not in c for c in t.calls("prompt"))
        assert t.screen.cursor_line().endswith(FACE)
        t.send("print -r -- T${+functions[TRAPINT]}${+functions[__goblin_lline]}${#${(k)widgets[(I)azhw*]}}\r")
        t.wait_text("T010")                                            # no trap of ours, no hook widget registered


def test_reload_and_exec_keep_one_ticker_and_one_goblin(tmp_path):
    with Term(tmp_path) as t:
        t.start()
        t.send("source %s\r" % t.rc)
        t.wait(lambda: t.prompts() >= 2 and t.count() == 8, "prompt")
        t.settle(0.5)
        assert len(t.kids()) == 1 and t.count() == 8
        t.send("exec zsh -d -i\r")
        t.settle(0.8)
        t.run("echo ex$((1+1))", "ex2")
        assert len(t.kids()) == 1 and t.count() == 8
        t.send("print -r -- N${#${(@M)${(k)functions}:#TRAP*}}\r")
        t.wait_text("N1")                                              # TRAPALRM only: we define no TRAPINT


def test_sleepy_time_shows_the_still_z_face_and_stops_the_ticker(tmp_path):
    with Term(tmp_path, idle=1) as t:
        t.start()
        pid = t.ticker()
        t.wait(lambda: t.mood() == "sleepy", "the sleepy goblin", timeout=8)
        assert t.gone(pid, 2) and not t.kids()
        assert t.count() == 8 and "mood      ok" in "\n".join(t.rows())    # the current text stays
        t.settle(0.5)
        assert t.letter() == "A" and not t.kids()                      # still, no process while the user is away
        assert t.calls("prompt") == ["prompt --shell=zsh --no-cmd --head"]   # and no process was asked
        t.send("\r")                                                   # an empty Enter keeps it asleep
        t.wait(lambda: t.prompts() >= 2 and t.count() == 8, "the next prompt")
        assert t.mood() == "sleepy" and not t.kids()
        t.run("echo late$((1+1))", "late2")                            # a command wakes it
        assert t.mood() == "ok" and len(t.kids()) == 1


def test_deadline_without_live_sleep_ends_with_the_still_frame(tmp_path):
    with Term(tmp_path, idle=1, pre="TMOUT=1000") as t:                # the user owns TMOUT: no TRAPALRM
        t.start()
        pid = t.ticker()
        t.wait(lambda: t.gone(pid, 0.05), "the ticker's deadline", timeout=8)
        t.settle(0.3)
        assert t.count() == 8 and t.mood() == "ok" and t.letter() == "A"
        t.run("echo late$((1+1))", "late2")
        assert t.count() == 8


def test_greeting_wakes_inside_the_frames_call_and_prints_nothing(tmp_path):
    with Term(tmp_path, greet=True) as t:
        t.start()
        assert t.calls("status") == ["status --frames --wake"]
        assert t.screen.everything().count("mood      ") == 1          # only the moving one
        t.run("echo g$((1+1))", "g2")
        assert t.calls("status") == ["status --frames --wake"]


def test_greeting_falls_back_to_the_still_one_where_no_goblin_can_move(tmp_path):
    cases = {
        "old_stub": (dict(d=""), ["status --frames --wake", "status --brief"]),
        "c_locale": (dict(env={"LC_ALL": "C", "LANG": "C"}), ["status --brief --wake"]),
        "key_off": (dict(redraw=False), ["status --brief --wake"]),
        "theme": (dict(pre="starship_precmd() { :; }"), ["status --brief --wake"]),
        "not_a_tty": (dict(hook_wrap="{ %s } >/dev/null"), ["status --frames"]),
    }
    for name, (kw, want) in cases.items():
        sub = tmp_path / name
        sub.mkdir()
        with Term(sub, greet=True, **kw) as t:
            t.wait_prompt()
            t.send("echo n$((1+1))\r")
            t.wait_text("n2")
            assert t.calls("status") == want, (name, t.calls("status"))
            if name != "not_a_tty":
                if name != "not_a_tty":
                    t.wait(lambda: not t.kids(), "the short `goblin record` job ended", 2)


# ---- the real goblin in a pty ----------------------------------------------------------------

def real_term(tmp, rows=24, cols=100, cfg=("redraw = true", "greet = true"), env=None, strict=True, pre=""):
    class Real(Term):
        def __init__(self):
            self.tmp, self.screen, self.eof = tmp, Screen(rows, cols), False
            e = make_env(tmp, None, None, env)
            d = tmp / "config" / "prompt-goblin"
            d.mkdir(parents=True, exist_ok=True)
            (d / "config.toml").write_text("\n".join(cfg) + "\n")
            self.log = tmp / "none.log"
            self.rc = tmp / "zdot" / ".zshrc"
            self.rc.write_text("PS1='%s'\nPROMPT_EOL_MARK=''\n%s\n%seval \"$(goblin init zsh)\"\n%s"
                               % (MARK, pre, "set -u\nset -e\n" if strict else "", "set +e\n" if strict else ""))
            self.child = pexpect.spawn(ZSH, ["-d", "-i"], env=e, cwd=str(tmp / "work"), encoding="utf-8",
                                       dimensions=(rows, cols), timeout=20)
            self.child.delaybeforesend = 0.0

        def rows(self):
            return [l for l in self.screen.lines() if "mood      " in l]

        def count(self):
            return len(self.rows())

        def shown(self):
            return self.count() == 1
    return Real()


def leftovers(tmp):
    r = subprocess.run(["pgrep", "-f", str(tmp)], capture_output=True, text=True)
    return [p for p in r.stdout.split() if p != str(os.getpid())]


def test_real_goblin_session_moves_follows_the_mood_and_leaves_nothing(tmp_path):
    set_state(tmp_path, "sad", 2)
    t = real_term(tmp_path)
    try:
        with t:
            t.wait_text("mood      ok (age 0)")                        # woken by the new terminal
            pid = t.ticker()
            shapes = set()
            for _ in range(60):                                        # the ok blink: eyes shut for 0.2 s of 3.0
                t.pump(0.1)
                shapes.add("".join(t.screen.lines()[:8]))
                if len(shapes) > 1:
                    break
            assert len(shapes) > 1, "the picture never changed"
            assert "\u2584" in "".join(t.screen.lines()[:8])
            t.wait(lambda: t.line() == MARK.rstrip(), "prompt")
            t.send("true\r")
            assert t.gone(pid)
            t.wait(lambda: t.prompts() >= 2 and t.has("mood      ok"), "next prompt")
            t.send("false\r")                                          # a failing command: sad, badge [1] alone
            t.wait(lambda: t.prompts() >= 3 and t.has("mood      sad"), "the sad goblin")
            t.settle(0.3)
            assert t.screen.cursor_line().rstrip().endswith("[1]") and "(; _ ;)" not in t.screen.everything()
            assert [l for l in t.screen.lines() if "[1]" in l] == [t.screen.cursor_line()]
            t.send("goblin pet\r")
            t.wait(lambda: t.has("mood      love"), "the love goblin")
            t.send("seq 1 60\r")                                       # pushes lines into the scrollback
            t.wait(lambda: t.has("60") and t.count() == 1 and t.line() == MARK.rstrip(), "scrolled, new prompt")
            t.settle(0.3)
            t.abort("echo x")
            t.wait(lambda: t.line() == MARK.rstrip() and t.has("echo x"), "after Ctrl-C")
            t.settle(0.4)
            assert t.screen.everything().count("mood      ") == 1       # the old one was wiped, the new one moves
            assert SHOWN not in "\n".join(t.screen.scroll) and len(t.kids()) == 1
    finally:
        pass
    assert leftovers(tmp_path) == []


@pytest.mark.parametrize("name,kw", [
    ("no_color", {"env": {"NO_COLOR": "1"}}),
    ("color_off", {"cfg": ("redraw = true", "greet = true", "color = false")}),
    ("short", {"rows": 12}),
    ("narrow", {"cols": 40}),
])
def test_real_goblin_falls_back_to_the_small_face(tmp_path, name, kw):
    with real_term(tmp_path, **kw) as t:
        t.wait(lambda: t.prompts() >= 1, "the first prompt")
        t.send("echo f$((1+1))\r")
        t.wait_text("f2")
        t.wait(lambda: t.prompts() >= 2, "the next prompt")
        t.settle(0.3)
        assert "\u2584" not in t.screen.everything() and not t.kids()      # no picture, nothing moves
        assert t.screen.everything().count("mood      ") <= 1               # at most the still greeting text
        assert "(o . o)" in t.screen.text()                                 # the small face is there


# ---- review round 1: PROMPT edited by others, wrapped lines, Ctrl-G, jobs, failing hooks, Ctrl-C in a search ------

def goblins(t):
    """Goblin pictures on screen and in the scrollback together (a still or a moving one alike)."""
    return t.screen.everything().count("mood      ")


def test_prompt_edited_by_a_widget_then_enter_before_the_tick_leaves_no_frozen_goblin(tmp_path):
    post = "__ed() { PROMPT=${PROMPT/PGMARK/QQMARK}; zle reset-prompt }\nzle -N __ed\nbindkey '^T' __ed"
    with Term(tmp_path, d="300 300", rows=60, post=post) as t:           # 3 s steps: Enter always comes first
        t.start()
        for n in (1, 2, 3):
            t.send("\x14echo e%d$((1+1))\r" % n)
            t.wait_text("e%d2" % n)
            t.wait(lambda: t.count() == 8 and t.line() == "QQMARK>", "the next prompt with its goblin")
        t.settle(0.3)
        assert goblins(t) == 1 and SHOWN not in "\n".join(t.screen.scroll)   # no frozen picture on a finished line
        assert len(t.kids()) == 1


def test_prompt_wrapped_by_a_later_precmd_hook_leaves_no_frozen_goblin(tmp_path):
    post = "__w() { PROMPT=\"(env) ${PROMPT#\\(env\\) }\" }\nadd-zsh-hook precmd __w"
    with Term(tmp_path, d="300 300", rows=40, post=post) as t:
        t.wait_text("(env) ")
        t.wait(lambda: not t.kids(), "the goblin switched off")
        for n in (1, 2):
            t.send("echo w%d$((1+1))\r" % n)
            t.wait_text("w%d2" % n)
            t.wait(lambda: sum(l.startswith("(env) ") for l in t.screen.lines()) >= n + 1, "the next prompt")
        t.settle(0.3)
        assert t.count() == 0 and goblins(t) == 0 and SHOWN not in t.screen.everything()
        assert t.screen.everything().count("(env) (env)") == 0         # wrapped once per prompt, not stacked


def test_prompt_edited_while_the_goblin_sleeps_leaves_no_frozen_goblin(tmp_path):
    post = "__ed() { PROMPT=${PROMPT/PGMARK/QQMARK}; zle reset-prompt }\nzle -N __ed\nbindkey '^T' __ed"
    with Term(tmp_path, idle=1, rows=40, post=post) as t:
        t.start()
        t.wait(lambda: t.mood() == "sleepy" and not t.kids(), "asleep", timeout=8)
        t.send("\x14echo s$((1+1))\r")
        t.wait_text("s2")
        t.wait(lambda: t.count() == 8 and t.line() == "QQMARK>", "the next prompt")
        t.settle(0.3)
        assert goblins(t) == 1


def test_a_tall_prompt_gets_no_goblin(tmp_path):
    pre = "PROMPT=$'%s%s'" % ("".join("%d\\n" % i for i in range(1, 16)), MARK)
    with Term(tmp_path, pre=pre) as t:
        t.wait_prompt()
        t.settle(0.3)
        assert t.count() == 0 and not t.kids() and FACE in t.screen.text()


def test_ctrl_g_at_the_prompt_leaves_one_goblin(tmp_path):
    with Term(tmp_path, d="10 10") as t:
        t.start()
        t.send("echo q")
        t.wait(lambda: t.line() == MARK + "echo q", "typed")
        t.send("\x07")
        t.wait(lambda: t.prompts() >= 2 and t.count() == 8 and t.line() == MARK.rstrip(), "a new prompt")
        t.settle(0.3)
        assert goblins(t) == 1 and len(t.kids()) == 1 and FACE not in t.screen.everything()


def test_a_job_ending_at_the_prompt_leaves_one_goblin(tmp_path):
    with Term(tmp_path, d="10 10") as t:
        t.start()
        t.send("sleep 1 &\r")
        t.wait(lambda: t.prompts() >= 2 and t.line() == MARK.rstrip(), "the prompt after the job started")
        assert t.count() == 0                                          # a running job: the small face for this prompt
        t.wait(lambda: t.has("done"), "the job's notice", timeout=6)
        t.send("echo j$((1+1))\r")
        t.wait_text("j2")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the goblin is back")
        t.settle(0.3)
        assert goblins(t) == 1


def test_a_failing_user_line_finish_hook_does_not_leave_goblins(tmp_path):
    post = "__lf() { return 1 }; autoload -Uz add-zle-hook-widget; add-zle-hook-widget line-finish __lf"
    with Term(tmp_path, d="300 300", rows=40, post=post) as t:
        t.start()
        for n in (1, 2):
            t.run("echo h%d$((1+1))" % n, "h%d2" % n)
        t.settle(0.3)
        assert goblins(t) == 1 and len(t.kids()) == 1


def _repo(tmp):
    from test_t29_acceptance import init_repo
    init_repo(tmp)


def test_real_second_terminal_follows_a_mood_change_made_in_the_first(tmp_path):
    a = real_term(tmp_path, cfg=("redraw = true",))
    b = None
    try:
        with a:
            a.wait_text("mood      ok")
            b = real_term(tmp_path, cfg=("redraw = true",))
            with b:
                b.wait_text("mood      ok")
                a.send("false\r")
                a.wait(lambda: a.has("mood      sad") and a.line() == MARK.rstrip(), "a shows sad")
                b.send("true\r")                                       # b's next prompt reads the stored mood
                b.wait(lambda: b.has("mood      sad") and b.line() == MARK.rstrip(), "b follows to sad")
                assert b.screen.everything().count("mood      ") == 1
    finally:
        if b is not None:
            b.close()
    assert leftovers(tmp_path) == []


def test_real_session_with_a_commit_pet_and_sleep_follows_the_stored_mood(tmp_path):
    _repo(tmp_path)
    with real_term(tmp_path, cfg=("redraw = true",)) as t:
        t.wait_text("mood      ok")
        seen = []
        for line, want in (("false", "sad"), ("goblin pet", "love"), ("goblin sleep", "sleepy"),
                           ("git " + "commit -q --allow-empty -m x", "love")):
            t.send(line + "\r")
            t.wait(lambda: t.line() == MARK.rstrip() and t.has("mood      " + want), line)
            t.settle(0.2)
            seen.append(t.screen.everything().count("mood      "))
        assert seen == [1, 1, 1, 1]                                    # one goblin each time, always the stored mood


def test_real_nested_shell_with_redraw_shows_one_goblin_per_shell(tmp_path):
    with real_term(tmp_path, cfg=("redraw = true",)) as t:
        t.wait_text("mood      ok")
        t.send("zsh -d -i\r")
        t.wait(lambda: t.line() == MARK.rstrip() and t.screen.everything().count("zsh -d -i") == 1 and t.count() == 1, "nested prompt")
        t.settle(0.5)
        assert t.screen.everything().count("mood      ") == 1
        t.send("exit\r")
        t.wait(lambda: t.count() == 1 and t.line() == MARK.rstrip() and t.screen.everything().count("mood      ") == 1, "back in the outer shell")
        t.wait(lambda: len(t.kids()) == 1, "the outer ticker")


def test_editing_keys_survive_the_moving_frames(tmp_path):
    """Fast typing, Up (up-line-or-beginning-search) and yank then yank-pop, all while frames change."""
    post = ("autoload -Uz up-line-or-beginning-search; zle -N up-line-or-beginning-search\n"
            "bindkey '^[[A' up-line-or-beginning-search; bindkey '^[y' yank-pop\n"
            "print -s 'echo alpha-one'; print -s 'echo beta'; print -s 'echo alpha-two'")
    typed = "echo abcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    with Term(tmp_path, post=post, d="3 3") as t:
        t.start()
        t.send(typed, slow=0.013)
        line = MARK + typed
        t.wait(lambda: t.line() == line, "the typed line")
        seen = set()
        for _ in range(15):                                            # frames keep changing under the line
            t.pump(0.02)
            seen.add(t.letter())
            t.wait(lambda: t.line() == line and t.screen.x >= len(line), "the line intact after a redraw", 2)
        assert seen == {"A", "B"} and t.count() == 8
        t.send("\r")
        t.wait(lambda: typed[5:] in t.screen.lines(), "the command's output")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the next prompt")
        assert typed[5:] in t.screen.lines()
        t.send("echo al\x1b[A")                                        # Up
        t.wait(lambda: t.line() == MARK + "echo alpha-two", "first Up")
        t.alternates()                                                 # frames change between the two keys
        t.send("\x1b[A")
        t.wait(lambda: t.line() == MARK + "echo alpha-one", "second Up goes on to the older match")
        t.send("\x15one\x17two\x17")                                 # kill "one", kill "two"
        t.wait(lambda: t.line() == MARK.rstrip(), "line emptied")
        t.send("\x19")                                                 # yank: "two"
        t.wait(lambda: t.line() == MARK + "two", "yank")
        t.alternates()                                                 # a frame between yank and yank-pop
        t.send("\x1by")
        t.wait(lambda: t.line() == MARK + "one", "yank-pop cycles to the older kill")


def test_completion_and_search_keep_the_goblin(tmp_path):
    """Tab list, menu select, Ctrl-R, and Ctrl-C / Ctrl-G that end only a search (the same line goes on)."""
    pre = ("zmodload zsh/complist\nzstyle ':completion:*' menu select\n"
           "autoload -Uz compinit; compinit -u -d \"$ZDOTDIR/zcd\"")
    with Term(tmp_path, d="40 40", pre=pre) as t:                       # near the real speed: at 0.05 s a search often loses Ctrl-C
        t.start()
        t.send("ls a")
        t.wait(lambda: t.line() == MARK + "ls a", "line")
        t.send("\t\t")
        t.wait(lambda: any("a1" in l and "a2" in l for l in t.screen.lines()), "the menu")
        t.settle(0.6)
        assert any("a1" in l and "a2" in l for l in t.screen.lines())
        t.send("\x07")                                                 # Ctrl-G ends only the selection
        t.wait(lambda: t.line() == MARK + "ls a" and t.count() == 8, "the goblin stays after Ctrl-G in the menu")
        t.send("\x15")
        for key in ("\x03", "\x07"):
            t.send("echo keep")
            t.wait(lambda: t.line() == MARK + "echo keep", "typed")
            t.send("\x12ec")
            t.wait_text("i-search: ec_")
            t.settle(0.4)
            t.wait(lambda: any("i-search" in l for l in t.screen.lines()) and t.count() == 8, "the search with the goblin")
            t.press_lossy(key, lambda: not t.has("i-search"), "search ended by %r" % key)
            t.wait(lambda: t.line() == MARK + "echo keep", "the same line goes on")
            t.alternates()
            assert t.count() == 8 and len(t.kids()) == 1 and goblins(t) == 1, repr(key)
            t.send("\x15")
        t.press_lossy("\x03", lambda: t.prompts() >= 2 and t.count() == 8 and t.line() == MARK.rstrip(), "a new goblin at a new prompt")


def test_one_session_of_keys_window_and_buffer(tmp_path):
    """Mood change, Ctrl-L, clear, Ctrl-C, a tall buffer, a wrapped line and a resize in one shell."""
    tall = ("__tall() { BUFFER=$'%s'; CURSOR=$#BUFFER; zle redisplay }\n"
            "zle -N __tall; bindkey '^T' __tall") % ("\\n".join(["echo a"] * 17))
    with Term(tmp_path, d="40 40", post=tall) as t:
        t.start()
        t.alternates()
        rows = t.screen.lines()
        first = next(i for i, l in enumerate(rows) if SHOWN in l)
        assert rows[first + 8].startswith(MARK.rstrip()) and "mood      ok" in rows[first + 3]   # text on rows 4-5
        assert "counters" in rows[first + 4]
        t.send("export STUB_MOOD=sad; echo m$((1+1))\r")                # a mood change shows above the next prompt
        t.wait_text("m2")
        t.wait(lambda: t.count() == 8 and t.mood() == "sad" and t.line() == MARK.rstrip(), "the sad goblin")
        assert "mood      sad (age 0)" in "\n".join(t.rows()) and not t.calls("status --brief")
        t.send("export STUB_MOOD=ok; echo m$((1+2))\r")
        t.wait(lambda: t.mood() == "ok" and t.count() == 8, "ok again")
        t.send("echo x")                                               # Ctrl-L: at the top, still moving
        t.wait(lambda: t.line() == MARK + "echo x", "line")
        t.send("\x0c")
        t.wait(lambda: SHOWN in t.screen.lines()[0] and t.line() == MARK + "echo x", "redraw at the top")
        t.alternates()
        t.send("\x15clear\r")                                         # clear
        t.wait(lambda: t.count() == 8 and SHOWN in t.screen.lines()[0] and not t.anywhere("m2") and t.line() == MARK.rstrip(), "cleared")
        pid = t.ticker()
        t.send("\x14")                                                 # a widget fills the buffer with 17 lines
        t.wait(lambda: t.count() == 0, "the goblin dropped")
        t.wait(lambda: t.gone(pid, 0.05) and FACE in t.screen.text(), "the small face after the drop", 4)
        t.send("\x15")
        t.send("echo s$((1+1))\r")
        t.wait_text("s2")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the goblin is back at the next prompt")
        t.send("echo " + "x" * 1700)                                   # a wrapped line: no ticks push rows out
        t.wait(lambda: t.count() == 0 and not t.kids(), "the goblin dropped")
        before = len(t.screen.scroll)
        t.settle(1.0)
        assert SHOWN not in t.screen.everything() and len(t.screen.scroll) == before
        t.send("\x15echo ok$((1+1))\r")
        t.wait_text("ok2")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the goblin is back")
        pid = t.ticker()
        t.child.setwinsize(24, 40)                                     # too narrow for the text
        t.wait(lambda: t.count() == 0 and FACE in t.screen.text(), "the goblin dropped, the small face back")
        assert t.gone(pid, 2)
        t.send("echo r$((1+1))\r")
        t.wait_text("r2")
        t.wait(lambda: t.prompts() >= 2, "the next prompt")
        t.settle(0.3)
        assert t.count() == 0 and not t.kids()                         # 40 columns: no goblin
        t.child.setwinsize(24, 100)
        t.send("echo w$((1+1))\r")
        t.wait_text("w2")
        t.wait(lambda: t.count() == 8, "the goblin is back at the next prompt")
        assert len(t.kids()) == 1 and goblins(t) == 1
        pid = t.ticker()
        t.abort("echo c")                                              # Ctrl-C: the old ticker goes, the old goblin is wiped
        t.wait(lambda: t.count() == 8 and t.has("echo c") and t.line() == MARK.rstrip(), "after Ctrl-C")
        assert t.gone(pid)
        t.newest_alternates()
        assert goblins(t) == 1 and len(t.kids()) == 1


# ---- review round 2: user variables, a search ended by Ctrl-C, plugin-wrapped widgets, wide text, stopped jobs ----

def test_the_hook_leaves_the_users_reply_alone(tmp_path):
    with Term(tmp_path, d="10 10") as t:
        t.start()
        t.send("read\r")
        t.wait(lambda: t.count() == 0 and not t.kids(), "read waits for its input")
        t.settle(0.2)
        t.send("hello\r")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the next prompt")
        t.send("echo REPLY=$REPLY\r")
        t.wait_text("REPLY=hello")                                     # a global REPLY set by us would read 1 or 2
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the next prompt")
        t.send("IFS=:; echo i$((1+1))\r")                              # a changed IFS must not break the next prompts
        t.wait_text("i2")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the goblin with the user's IFS")
        t.send("IFS=$' \\t\\n'; match=keep; echo m${match}\r")
        t.wait_text("mkeep")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the last prompt")
        assert goblins(t) == 1


def test_a_search_ended_by_ctrl_c_does_not_hide_later_ctrl_c_and_ctrl_g(tmp_path):
    with Term(tmp_path, d="10 10") as t:
        t.start()
        for n, keys in enumerate(("\x03", "\x07")):                    # the second key on the same line
            t.send("echo keep")
            t.wait(lambda: t.line() == MARK + "echo keep", "typed")
            t.send("\x12ec")
            t.wait_text("i-search: ec_")
            t.press_lossy("\x03", lambda: not t.has("i-search") and t.line() == MARK + "echo keep", "search ended")   # ends only the search
            t.settle(0.3)
            t.press_lossy(keys, lambda: t.prompts() >= 2 + n and t.line() == MARK.rstrip() and t.count() >= 8, "a new prompt")
            t.settle(0.3)
            assert goblins(t) == 1, repr(keys)                          # Ctrl-C wipes the old goblin, Ctrl-G takes it away
        t.send("echo keep")                                            # and at the next prompt after a search
        t.wait(lambda: t.line() == MARK + "echo keep", "typed")
        t.send("\x12ec")
        t.wait_text("i-search: ec_")
        t.press_lossy("\x03", lambda: not t.has("i-search"), "search ended")
        t.settle(0.3)
        t.send("\r")
        t.wait(lambda: t.count() >= 8 and t.line() == MARK.rstrip(), "prompt")
        t.abort("echo more")
        t.wait(lambda: t.line() == MARK.rstrip() and t.has("echo more"), "after Ctrl-C")
        t.settle(0.3)
        t.newest_alternates()                                          # the shell works and the newest goblin moves


PLUGIN = ("autoload -Uz add-zsh-hook\n"
          "__pl_acc() { zle plg-orig-accept-line }; __pl_sb() { zle plg-orig-send-break }\n"
          "__pl_wrap() { [[ -n ${__pl_done-} ]] && return; __pl_done=1; zle -A accept-line plg-orig-accept-line; zle -A send-break plg-orig-send-break\n"
          "  zle -N accept-line __pl_acc; zle -N send-break __pl_sb; add-zsh-hook -d precmd __pl_wrap }\n"
          "add-zsh-hook precmd __pl_wrap")


def test_widgets_wrapped_by_a_plugin_before_us_still_give_one_goblin(tmp_path):
    """A stand-in for zsh-autosuggestions: it wraps accept-line and send-break in an earlier precmd hook."""
    post = "__lf() { return 1 }; autoload -Uz add-zle-hook-widget; add-zle-hook-widget line-finish __lf"
    with Term(tmp_path, d="300 300", rows=40, pre=PLUGIN, post=post) as t:
        t.start()
        for n in (1, 2):                                               # Enter with a failing user hook
            t.run("echo p%d$((1+1))" % n, "p%d2" % n)
        t.send("echo q")
        t.wait(lambda: t.line() == MARK + "echo q", "typed")
        t.send("\x07")                                                 # Ctrl-G
        t.wait(lambda: t.prompts() >= 4 and t.count() == 8 and t.line() == MARK.rstrip(), "a new prompt")
        for _ in range(2):                                             # re-loads must not chain the wrapper to itself
            t.send("source %s\r" % t.rc)
            t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and t.has("source"), "after the re-load")
            t.settle(0.5)
        t.abort("echo r", "\x07")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and t.has("echo r"), "after Ctrl-G")
        t.run("echo z$((1+1))", "z2")
        t.settle(0.3)
        assert goblins(t) == 1 and not t.anywhere("nested")


def test_wide_characters_count_by_their_display_width(tmp_path):
    with Term(tmp_path, d="10 10", cols=80) as t:
        t.start()
        t.send("echo " + "\u65e5" * 900)                               # 900 wide characters: 22 rows, but 12 as characters
        t.wait(lambda: t.count() == 0 and not t.kids(), "the goblin dropped")
        before = len(t.screen.scroll)
        t.settle(0.8)
        assert SHOWN not in t.screen.everything() and len(t.screen.scroll) == before


def test_a_stopped_job_does_not_hide_the_goblin(tmp_path):
    with Term(tmp_path, d="10 10") as t:
        t.start()
        t.send("sleep 60\r")
        t.wait(lambda: t.count() == 0, "the command runs, the goblin is gone")
        t.settle(0.3)
        t.send("\x1a")                                                 # Ctrl-Z: a stopped job, it cannot end by itself
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the goblin at the prompt after the stop")
        t.send("kill -9 %1; wait; echo k$((1+1))\r")
        t.wait_text("k2")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the next prompt")


# ---- review round 3: Enter must always run the user's command; wrapping decided from the widget, not markers ------

def test_a_user_accept_line_that_needs_extended_glob_still_runs_the_line(tmp_path):
    pre = ("zmodload zsh/zle\nsetopt extended_glob\n"
           "__ua() { [[ ABC == (#i)abc ]] && zle .accept-line }\nzle -N accept-line __ua")
    with Term(tmp_path, d="300 300", pre=pre) as t:
        t.start()
        t.run("echo ea$((1+1))", "ea2")                                # our wrapper must not change the user's options
        t.run("echo eb$((1+1))", "eb2")
        assert goblins(t) == 1


SELF_GUARD = ("zmodload zsh/zle zsh/zleparameter\n"
              "__a() { print -r -- A >> \"$ZDOTDIR/a.log\"; zle orig-al }\n"
              "[[ ${widgets[accept-line]-} == user:__a ]] || { zle -A accept-line orig-al; zle -N accept-line __a }")


def test_a_self_guarding_user_wrap_survives_source_without_recursion(tmp_path):
    log = tmp_path / "zdot" / "a.log"
    with Term(tmp_path, d="300 300", pre=SELF_GUARD) as t:
        t.start()
        for _ in range(2):
            t.send("source %s\r" % t.rc)
            t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and t.has("source"), "after the re-load")
            t.settle(0.4)
        before = len(log.read_text().split()) if log.exists() else 0
        t.run("echo sg$((1+1))", "sg2")
        assert len(log.read_text().split()) - before == 1               # the user's widget ran once per Enter
        assert not t.anywhere("recursion") and not t.anywhere("job table") and goblins(t) == 1


def test_a_reload_that_replaces_the_widget_is_wrapped_again(tmp_path):
    pre = ("zmodload zsh/zle\n__mine() { zle .send-break }\nzle -N send-break __mine\n"
           "__lf() { return 1 }; autoload -Uz add-zle-hook-widget; add-zle-hook-widget line-finish __lf\n"
           "__ma() { zle .accept-line }\nzle -N accept-line __ma")
    with Term(tmp_path, d="300 300", rows=40, pre=pre) as t:
        t.start()
        for _ in range(2):
            t.send("source %s\r" % t.rc)                                # the rc replaces both widgets again
            t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and t.has("source"), "after the re-load")
            t.settle(0.4)
        t.abort("echo g", "\x07")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "a new prompt after Ctrl-G")
        t.run("echo rl$((1+1))", "rl2")                                 # Enter with the failing hook: one goblin
        t.settle(0.3)
        assert goblins(t) == 1


def test_all_export_and_exec_zsh_still_wrap(tmp_path):
    with Term(tmp_path, d="300 300", rows=40, pre="setopt all_export") as t:
        t.start()
        t.send("exec zsh -d -i\r")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and t.has("exec zsh"), "the new shell")
        t.settle(0.5)
        t.abort("echo g", "\x07")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and t.prompts() >= 2, "a new prompt after Ctrl-G")
        t.settle(0.3)
        assert goblins(t) == 1


def test_a_stopped_job_before_a_running_one_still_hides_the_goblin(tmp_path):
    with Term(tmp_path, d="10 10") as t:
        t.start()
        t.send("sleep 60\r")
        t.wait(lambda: t.count() == 0, "the command runs")
        t.settle(0.3)
        t.send("\x1a")                                                 # a stopped job first in the list
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the prompt after the stop")
        t.send("sleep 1.5 &\r")                                        # then a running one
        t.wait(lambda: t.count() == 0 and t.line() == MARK.rstrip(), "the small face while a job runs")
        t.wait(lambda: t.has("done"), "the job's notice", timeout=6)
        t.send("kill -9 %1; echo k$((1+1))\r")
        t.wait_text("k2")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the goblin is back")
        t.settle(0.3)
        assert goblins(t) == 1


@pytest.mark.parametrize("breakage", ["return 1", "eval 'print ${(}bad}'"])
def test_enter_runs_the_command_once_even_if_our_transient_fails(tmp_path, breakage):
    ran = tmp_path / "zdot" / "ran.log"
    post = "__goblin_lfinish() { %s }" % breakage
    with Term(tmp_path, d="300 300", post=post) as t:
        t.start()
        t.send("print -r -- RAN >> \"$ZDOTDIR/ran.log\"; echo en$((1+1))\r")
        t.wait_text("en2")
        t.wait(lambda: t.prompts() >= 2 and t.line() == MARK.rstrip(), "the next prompt")
        assert ran.read_text().split() == ["RAN"]                      # exactly once
        t.abort("echo q", "\x07")                                      # Ctrl-G through a failing transient: a new prompt
        t.wait(lambda: t.prompts() >= 3 and t.line() == MARK.rstrip(), "a new prompt after Ctrl-G")


# ---- simpler version: no signal trap of ours; widgets wrapped once per load ------------------------------------

def test_we_define_no_trapint_and_leave_the_users_int_handlers_alone(tmp_path):
    with Term(tmp_path, d="10 10") as t:                               # nothing of ours: no TRAPINT, no INT trap
        t.start()
        t.send("print -r -- T${+functions[TRAPINT]}$(trap | grep -c INT)\r")
        t.wait_text("T00")
    for how, pre in (("function", "TRAPINT() { print -r -- U >> $ZDOTDIR/int.log; return $(( 128 + $1 )) }"),
                     ("trap", "trap 'print -r -- U >> $ZDOTDIR/int.log' INT")):
        sub = tmp_path / how
        sub.mkdir()
        with Term(sub, d="10 10", pre=pre) as t:
            t.start()
            before = "print -r -- B${#functions[TRAPINT]}${+functions[TRAPINT]}"
            t.send("%s\r" % before)
            t.wait(lambda: any(l.startswith("B") for l in t.screen.lines()), "the trap listing")
            first = next(l for l in t.screen.lines() if l.startswith("B") and "$" not in l)
            for _ in range(2):
                t.send("source %s\r" % t.rc)                           # a re-load must not touch the user's trap
                t.wait(lambda: t.count() >= 8 and t.line() == MARK.rstrip(), "after the re-load")
            t.send("%s\r" % before)
            t.wait(lambda: sum(l == first for l in t.screen.lines()) >= 2, "the same trap after two re-loads")


def test_an_old_trapint_of_ours_is_removed_on_a_reload_but_never_a_users(tmp_path):
    old = "TRAPINT() { emulate -L zsh; zle && __goblin_lfinish; return $(( 128 + $1 )) }"
    with Term(tmp_path, d="10 10") as t:
        t.start()
        t.send(old + "\r")                                             # what the hook of rounds 1-3 left in a shell
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the prompt after the definition")
        t.send("source %s\r" % t.rc)
        t.wait(lambda: t.count() >= 8 and t.line() == MARK.rstrip() and t.has("source"), "after the re-load")
        t.send("print -r -- G${+functions[TRAPINT]}\r")
        t.wait_text("G0")                                              # gone
    sub = tmp_path / "own"
    sub.mkdir()
    with Term(sub, d="10 10", post="TRAPINT() { print -r -- U >> $ZDOTDIR/int.log; return $(( 128 + $1 )) }") as t:
        t.start()
        t.send("source %s\r" % t.rc)
        t.wait(lambda: t.count() >= 8 and t.line() == MARK.rstrip() and t.has("source"), "after the re-load")
        t.send("print -r -- G${+functions[TRAPINT]}\r")
        t.wait_text("G1")                                              # the user's own stays


def test_ctrl_c_leaves_a_working_shell_with_one_moving_goblin_at_the_new_prompt(tmp_path):
    with Term(tmp_path, d="40 40") as t:
        t.start()
        t.abort("echo x")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and t.has("echo x"), "a new prompt")
        t.newest_alternates()                                          # the new goblin moves
        assert len(t.kids()) == 1 and goblins(t) == 1                  # one ticker; the old goblin is wiped, the cancelled line stays
        t.send("echo ok$((1+1))\r")
        t.wait_text("ok2")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the next prompt")
        assert len(t.kids()) == 1 and FACE not in t.screen.everything()


PLUGIN_BEFORE_USER = ("zmodload zsh/zle zsh/zleparameter\nautoload -Uz add-zsh-hook\n"
                      "__ua() { print -r -- M >> \"$ZDOTDIR/ord.log\"; zle .accept-line }; zle -N accept-line __ua\n")
# a stand-in for a plugin that wraps again at every prompt unless its own wrapper is on top (new functions each time)
REWRAP = ("__pl_n=0\n"
          "__pl_wrap() { [[ ${widgets[accept-line]-} == user:__pl_acc_$__pl_n ]] && return\n"
          "  (( __pl_n++ )); zle -A accept-line plg-orig-$__pl_n\n"
          "  eval \"__pl_acc_$__pl_n() { print -r -- P >> \\\"\\$ZDOTDIR/ord.log\\\"; zle plg-orig-$__pl_n }\"\n"
          "  zle -N accept-line __pl_acc_$__pl_n }\n"
          "add-zsh-hook precmd __pl_wrap\n")


@pytest.mark.parametrize("order", ["plugin_before_us", "plugin_after_us"])
def test_a_plugin_that_wraps_at_every_prompt_never_hides_the_users_accept_line(tmp_path, order):
    log = tmp_path / "zdot" / "ord.log"
    ran = tmp_path / "zdot" / "ran.log"
    kw = dict(pre=PLUGIN_BEFORE_USER + REWRAP) if order == "plugin_before_us" else dict(pre=PLUGIN_BEFORE_USER, post=REWRAP)
    with Term(tmp_path, d="300 300", rows=40, **kw) as t:
        t.start()
        sizes = []
        for n in range(1, 8):
            before = len(log.read_text().split("\n")) if log.exists() else 0
            t.send("print -r -- R >> \"$ZDOTDIR/ran.log\"; echo e%d$((1+1))\r" % n)
            t.wait_text("e%d2" % n)
            t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the next prompt")
            lines = log.read_text().split()
            assert lines.count("M") == 2 * (n - 1) + 1, (n, lines)   # the user's own widget ran on every Enter, once (2 Enters per round)
            t.send("print -r -- F${#${(k)functions[(I)__goblin_*]}}\r")
            t.wait(lambda: any(l.startswith("F") and l[1:].isdigit() for l in t.screen.lines()), "our function count")
            sizes.append(max(l for l in t.screen.lines() if l.startswith("F") and l[1:].isdigit()))
            t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the prompt after the count")
        assert ran.read_text().split() == ["R"] * 7                    # each command ran exactly once
        assert len(set(sizes)) == 1                                    # our functions do not grow
        assert not t.anywhere("recursion") and goblins(t) == 1


def test_ctrl_c_stress_the_shell_never_dies(tmp_path):
    """Random Ctrl-C at a moving goblin (fast steps): a lost key is allowed and counted, a dead shell is not."""
    import random
    import sys
    tools = str(Path(__file__).resolve().parent.parent / "_tools")
    sys.path.insert(0, tools)
    try:
        import ctrlc_stress
    finally:
        sys.path.remove(tools)
    r = ctrlc_stress.session(str(HOOKS / "zsh.sh"), 0.02, 40, random.Random(7), "frames", 1.5, 0.06, str(tmp_path / "s"), pre=0.0)
    assert not r["start_failed"] and r["counted"] + r["frozen"] == 40 and r["frozen"] <= 2
    assert r["deaths"] == [], r
    # a lost key is rare; this is not a measurement. 15 allows for a loaded 2-core machine (9 of 40 were lost on one);
    # a dead shell is never allowed
    assert r["lost"] <= 15, r


# ---- last fix: no zle watch-list change from a signal trap; a stale handler heals itself -----------------------

def _function_text(text, name):
    """The source of `name() { ... }` in the hook, comments removed. A top-level function ends where the next top-level
    line starts; an indented one (TRAPALRM) at the closing brace of the same indent."""
    import re
    lines = text.split("\n")
    start = next(i for i, l in enumerate(lines) if re.match(r" *%s\(\) \{" % re.escape(name), l))
    indent = len(lines[start]) - len(lines[start].lstrip())
    body = [lines[start]]
    for l in lines[start + 1:]:
        if indent == 0 and l and not l[0].isspace() and l[0] != "}":
            break
        body.append(l)
        if indent and l == " " * indent + "}":
            break
        if indent == 0 and l.startswith("}"):
            break
    return "\n".join(l.split(" #")[0] if not l.lstrip().startswith("#") else "" for l in body)


def test_trapalrm_cannot_reach_zle_f_or_an_fd_close():
    text = (HOOKS / "zsh.sh").read_text()
    trap = _function_text(text, "TRAPALRM")
    called = {"__goblin_compose", "__goblin_set", "__goblin_apply"}
    for name in ("__goblin_lstop", "__goblin_ldrop", "__goblin_lrestore", "__goblin_lfinish", "__goblin_install"):
        assert name not in trap, name                                  # nothing that removes the handler or closes the fd
    for body in [trap] + [_function_text(text, n) for n in called]:
        assert "zle -F" not in body and "exec {" not in body and "exec <" not in body
    assert "kill $__goblin_lpid" in trap                               # it only stops the ticker process
    exit_hook = _function_text(text, "__goblin_lexit") if "__goblin_lexit() {\n" in text else \
        [l for l in text.split("\n") if l.startswith("__goblin_lexit()")][0]
    assert "zle -F" not in exit_hook and "lstop" not in exit_hook      # zshexit can run from a hang-up


def test_sigalrm_gives_the_still_sleepy_face_and_leaves_no_ticker(tmp_path):
    import signal
    with Term(tmp_path, d="10 10") as t:
        t.start()
        t.alternates()
        t.send("q")
        t.wait(lambda: t.line() == MARK + "q", "typed")
        os.kill(t.child.pid, signal.SIGALRM)                           # the shell's own sleepy trap, from outside
        t.wait(lambda: t.mood() == "sleepy" and t.count() == 8, "the sleepy goblin")
        t.wait(lambda: not t.kids(), "no ticker left (the handler saw the end of the pipe)", 3)
        letter = t.letter()
        t.settle(0.6)
        assert t.letter() == letter and not t.kids() and t.line() == MARK + "q"      # still, and the typed text is intact
        t.send("\x15")
        t.send("echo late$((1+1))\r")
        t.wait_text("late2")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and t.mood() == "ok", "awake again with a moving goblin")
        t.alternates()
        assert len(t.kids()) == 1


def test_a_stale_handler_left_by_an_aborted_stop_heals_and_the_shell_does_not_spin(tmp_path):
    post = ('__dump() { { zle -F -L; print FD=$__goblin_lfd } > "$ZDOTDIR/dump" 2>&1 }; zle -N __dump; bindkey "^T" __dump')
    with Term(tmp_path, d="300 300", post=post) as t:
        t.start()
        # what a Ctrl-C that cut `__goblin_lstop` short would leave: our handler on an fd that is not our ticker and whose
        # pipe is at its end (readable for ever). It used to be called again and again, without end.
        t.send("exec {__sf}< <(print x); zle -F $__sf __goblin_ltick; print -r -- S$__sf\r")
        t.wait(lambda: any(l.startswith("S") and l[1:].isdigit() for l in t.screen.lines()), "the stale handler")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "the next prompt")

        def cpu():
            import subprocess
            stat = Path("/proc/%d/stat" % t.child.pid)
            if stat.exists():                                          # Linux: ps only has whole seconds; utime + stime in ticks
                f = stat.read_text().rsplit(")", 1)[1].split()
                return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")
            out = subprocess.run(["ps", "-o", "time=", "-p", str(t.child.pid)], capture_output=True, text=True).stdout.strip()
            m, sec = out.split(":")
            return int(m) * 60 + float(sec)
        t.settle(0.5)
        before = cpu()
        t.settle(1.5)
        assert cpu() - before < 0.4, "the shell spins"
        t.send("\x14")
        t.settle(0.4)
        dump = (tmp_path / "zdot" / "dump").read_text().split("\n")
        handlers = [l for l in dump if l.startswith("zle -F")]
        assert len(handlers) == 1, dump                                # only the real ticker's handler is left
        assert t.count() == 8 and len(t.kids()) == 1


def test_the_tick_handler_ignores_ctrl_c_while_it_runs_and_runs_no_trap_code():
    """A Ctrl-C that cuts the handler short broke zle's own state (the goblin stood still for good). The handler ignores
    SIGINT for its own length (`trap '' INT`, restored on return by localtraps): no code runs from a signal."""
    text = (HOOKS / "zsh.sh").read_text()
    tick = _function_text(text, "__goblin_ltick")
    assert "setopt localtraps" in tick and "trap '' INT" in tick
    assert not any(("trap " in l and "''" not in l) for l in tick.split("\n"))     # no trap with a body


# ---- T33: Ctrl-C wipes the old goblin (no trap of ours: the next precmd deletes its 8 rows) --------------------

USER_LINES = ["USER-LINE-%d" % i for i in range(1, 4)]    # wait for a whole line: the typed command contains the text too


def _cancel(t, text, keys=None, rows_expected=8):
    """Type `text` (or send `keys`), Ctrl-C; wait for the new prompt; check one goblin, the cancelled text intact, the
    user's own output untouched and nothing of any goblin in the scrollback."""
    if keys is not None:
        t.send(keys)
    elif text:
        t.send(text)
    tail = text.split("\n")[-1][-12:]
    if text:
        t.wait(lambda: tail in t.screen.cursor_line() or tail in "".join(t.screen.lines()), "the typed text")
    t.settle(0.25)                                                     # a frame or two have drawn the line
    def all_prompts():
        return sum(l.startswith(MARK.rstrip()) for l in t.screen.everything().split("\n"))
    before = all_prompts()
    t.send("\x03")
    t.wait(lambda: all_prompts() >= before + 1 and t.count() == rows_expected and t.line() == MARK.rstrip(), "a new prompt with one goblin")
    t.settle(0.3)
    assert t.count() == rows_expected and goblins(t) == 1, (text[:20], t.screen.text())
    flat = "".join(t.screen.lines())
    if text:
        assert "".join(text.split("\n")) in flat.replace("> ", "").replace(">", "") or text.split("\n")[0][:30] in flat, \
            ("the cancelled text is gone", text[:20])
    lines = t.screen.everything().split("\n")
    idx = [lines.index(u) for u in USER_LINES]
    assert idx == sorted(idx), "the user's output moved or went"
    assert not any(("FRAME-" in l or "mood      " in l) for l in t.screen.scroll), "a goblin in the scrollback"
    assert len(t.kids()) == 1


def test_ctrl_c_wipes_the_old_goblin_in_many_shapes_of_line(tmp_path):
    tall = ("__tall() { BUFFER=$'echo a\\necho b\\necho c'; CURSOR=$#BUFFER; zle redisplay }\n"
            "zle -N __tall; bindkey '^T' __tall")
    with Term(tmp_path, d="40 40", post=tall) as t:
        t.start()
        t.send("print -r -- %s\r" % " ".join(USER_LINES).replace(" ", "; print -r -- "))
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and "USER-LINE-3" in t.screen.lines(), "user output")
        _cancel(t, "")                                                 # an empty line
        _cancel(t, "echo hello")                                       # a short line
        _cancel(t, "echo " + "x" * 115)                                # a line over 2 rows
        _cancel(t, "echo " + "y" * 215)                                # a line over 3 rows
        _cancel(t, "e" * 92)                                           # exactly the window's width with the prompt
        _cancel(t, "echo a\necho b\necho c", keys="\x14")              # a buffer of 3 lines
        t.send("\x15")
        for i in range(6):                                             # six in a row, each at its own goblin
            _cancel(t, "z%d" % i)
        t.send("seq 1 40\r")                                           # a full window: the line sits at its bottom
        t.wait(lambda: t.has("40") and t.count() == 8 and t.line() == MARK.rstrip(), "seq 40")
        _cancel(t, "echo bottom")
        _cancel(t, "echo " + "w" * 120)
        t.run("echo fine$((1+1))", "fine2")                            # and the shell works
        assert goblins(t) == 1 and not any("mood      " in l for l in t.screen.scroll)


def test_ctrl_c_with_a_two_line_prompt(tmp_path):
    pre = "PROMPT=$'top-line\\n%s'" % MARK
    with Term(tmp_path, d="40 40", pre=pre) as t:
        t.start()
        t.send("print -r -- %s\r" % "; print -r -- ".join(USER_LINES))
        t.wait(lambda: t.count() == 8 and "USER-LINE-3" in t.screen.lines(), "user output")
        for text in ("", "echo two", "echo " + "x" * 120):
            before = t.prompts()
            t.send(text)
            t.settle(0.3)
            t.send("\x03")
            t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and t.screen.everything().count("top-line") >= 2, "a new prompt")
            t.settle(0.3)
            assert goblins(t) == 1 and not any("FRAME-" in l for l in t.screen.scroll)
            lines = t.screen.everything().split("\n")
            assert [lines.index(u) for u in USER_LINES] == sorted(lines.index(u) for u in USER_LINES)
        assert t.has("echo two") or "echo two" in t.screen.everything()


def test_ctrl_c_with_an_open_completion_list_never_damages_the_screen(tmp_path):
    pre = ("autoload -Uz compinit; compinit -u -d \"$ZDOTDIR/zcd\"")
    with Term(tmp_path, d="40 40", pre=pre) as t:
        t.start()
        t.send("print -r -- %s\r" % "; print -r -- ".join(USER_LINES))
        t.wait(lambda: t.count() == 8 and "USER-LINE-3" in t.screen.lines(), "user output")
        t.send("ls a")
        t.wait(lambda: t.line() == MARK + "ls a", "typed")
        t.send("\t")
        t.wait(lambda: any("a1" in l and "a2" in l for l in t.screen.lines()), "the list")
        t.settle(0.4)
        t.send("\x03")
        t.wait(lambda: t.line() == MARK.rstrip() and t.has("ls a"), "a new prompt")
        t.settle(0.4)
        everything = t.screen.everything()
        lines = everything.split("\n")
        assert [lines.index(u) for u in USER_LINES] == sorted(lines.index(u) for u in USER_LINES)   # the user's output is intact
        assert "ls a" in everything and not any("mood      " in l for l in t.screen.scroll)
        assert t.newest_letter() in ("A", "B") and len(t.kids()) == 1
        assert goblins(t) <= 2                                          # at worst the old one stays (documented), never more


@pytest.mark.parametrize("own", ["precmd", "trapint"])
def test_a_user_precmd_function_or_trapint_means_no_wipe_and_no_damage(tmp_path, own):
    pre = {"precmd": "precmd() { :; }", "trapint": "TRAPINT() { return $(( 128 + $1 )) }"}[own]
    with Term(tmp_path, d="40 40", pre=pre) as t:
        t.start()
        t.send("print -r -- %s\r" % "; print -r -- ".join(USER_LINES))
        t.wait(lambda: t.count() == 8 and "USER-LINE-3" in t.screen.lines(), "user output")
        t.send("echo keep")
        t.wait(lambda: t.line() == MARK + "echo keep", "typed")
        t.send("\x03")
        t.wait(lambda: t.line() == MARK.rstrip() and t.has("echo keep"), "a new prompt")
        t.settle(0.4)
        lines = t.screen.everything().split("\n")
        assert [lines.index(u) for u in USER_LINES] == sorted(lines.index(u) for u in USER_LINES)
        assert goblins(t) in (1, 2) and "echo keep" in t.screen.everything()
        if own == "precmd":
            assert goblins(t) == 2                                      # the old one stays as before: no wipe
        t.send("echo ok$((1+1))\r")
        t.wait_text("ok2")


def test_ctrl_c_after_ctrl_l_ctrl_g_ps2_sleep_and_resize_never_wipes_twice_or_wrongly(tmp_path):
    with Term(tmp_path, d="40 40", idle=2, rows=30) as t:
        t.start()
        t.send("print -r -- USER-LINE-1\r")
        t.wait(lambda: t.count() == 8 and "USER-LINE-1" in t.screen.lines(), "user output")
        t.send("echo cl")                                              # Ctrl-L: everything at the top, then Ctrl-C
        t.wait(lambda: t.line() == MARK + "echo cl", "typed")
        t.send("\x0c")
        t.wait(lambda: SHOWN in t.screen.lines()[0] and t.line() == MARK + "echo cl", "redraw at the top")
        t.settle(0.3)
        t.send("\x03")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and t.has("echo cl"), "after Ctrl-L and Ctrl-C")
        t.settle(0.3)
        assert goblins(t) == 1
        t.send("echo gg")                                              # Ctrl-G removes it by itself: nothing wiped twice
        t.wait(lambda: t.line() == MARK + "echo gg", "typed")
        t.settle(0.3)
        t.send("\x07")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and t.has("echo gg"), "after Ctrl-G")
        t.settle(0.3)
        assert goblins(t) == 1 and t.has("echo cl")                    # the earlier cancelled line was not eaten
        t.send("for i in 1 2\r")                                       # a PS2 line: the goblin went with the first Enter
        t.wait(lambda: t.has("for>") or t.has("for i in 1 2"), "PS2")
        t.settle(0.3)
        t.send("echo ps2")
        t.wait(lambda: t.has("echo ps2"), "typed at PS2")
        t.send("\x03")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip(), "a new prompt after PS2")
        t.settle(0.3)
        assert goblins(t) == 1 and not any("mood      " in l for l in t.screen.scroll)
        t.wait(lambda: t.mood() == "sleepy" and not t.kids(), "the sleepy goblin", 10)      # sleeping goblin, then Ctrl-C
        t.send("echo zz")
        t.wait(lambda: t.line() == MARK + "echo zz", "typed")
        t.send("\x03")
        t.wait(lambda: t.count() == 8 and t.line() == MARK.rstrip() and t.has("echo zz"), "after Ctrl-C on a sleeping goblin")
        t.settle(0.3)
        assert goblins(t) == 1
        t.send("echo rs")                                              # resize first: the goblin drops, Ctrl-C leaves a clean screen
        t.wait(lambda: t.line() == MARK + "echo rs", "typed")
        t.child.setwinsize(30, 40)
        t.settle(0.8)
        t.send("\x03")
        t.settle(0.6)
        assert t.has("echo rs") and t.has("echo zz") and t.has("echo gg")
