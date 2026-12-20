"""T27a: animate.frame (pure) and animate.play (fake terminal, fake sleep). No pty, no files."""
from __future__ import annotations

import os
import re
from collections import namedtuple

import pytest

from prompt_goblin import animate, sprites

CSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
HALF = "\u2584"
HEAD = ["mood      ok (age 1)", "counters  commands=1 fails=0 commits=0 pets=0"]
MOODS = ("ok", "happy", "sad", "panic", "sleepy", "love")
Size = namedtuple("Size", "columns lines")


def cells(row):
    return CSI.sub("", row)


def halves(rows, right=0):
    return {(r, c + right) for r, row in enumerate(rows) for c, ch in enumerate(cells(row)) if ch == HALF}


def loop_len(mood):
    return sum(m[0] for m in animate.MOVES[mood])


@pytest.mark.parametrize("level", (256, 24))
@pytest.mark.parametrize("mood", MOODS)
def test_frame_shape_and_halves(mood, level):
    still = sprites.rows(mood, level)
    allowed = set()
    for _n, face, up, right in animate.MOVES[mood]:
        base = sprites.rows(mood, level, face)
        allowed |= {(r - up, c + right) for r, c in halves(base)}
    for tick in range(2 * loop_len(mood)):
        rows, right = animate.frame(mood, level, tick)
        assert len(rows) == 8 and right in (0, 1)
        assert all(len(cells(r)) == 16 for r in rows)
        assert halves(rows, right) <= allowed
    assert animate.frame(mood, level, 0)[0] == still      # every loop starts on the still goblin


@pytest.mark.parametrize("mood", ("happy", "love"))
def test_hop_moves_whole_rows_and_keeps_them_intact(mood):
    still = sprites.rows(mood, 256)
    assert cells(still[0]).strip() == ""                  # nothing is cut off at the top
    rows, right = animate.frame(mood, 256, 7)
    assert right == 0 and rows[:7] == still[1:] and cells(rows[7]) == " " * 16
    assert animate.frame(mood, 256, 8)[0] == still


def test_loops_match_the_design():
    def seq(mood, ticks):
        out = []
        for t in range(ticks):
            rows, right = animate.frame(mood, 256, t)
            out.append((tuple(rows), right))
        return out
    ok = seq("ok", 15)
    assert len(set(ok[:14])) == 1 and ok[14] != ok[0]
    assert [f[1] for f in seq("panic", 4)] == [0, 1, 0, 1]
    assert len(set(seq("sad", 14)[:10])) == 1 and seq("sad", 14)[10] != seq("sad", 14)[0]
    sl = seq("sleepy", 13)
    assert sl[7] != sl[8] and len(set(sl[8:])) == 1       # "z" for 8 ticks, then 5 without
    assert animate.frame("snort", 256, 5) == (sprites.rows("snort", 256), 0)   # no loop: stands still


def test_closed_eyes_and_dry_face_are_built_from_existing_rects():
    ok_closed = animate.frame("ok", 256, 14)[0]
    assert ok_closed == sprites.rows("ok", 256, sprites.FACES["sleepy"][:3])
    assert animate.frame("sad", 256, 10)[0] == sprites.rows("sad", 256, animate.DRY)


class FakeOut:
    encoding = "utf-8"

    def __init__(self):
        self.parts = []

    def write(self, s):
        self.parts.append(s)

    def flush(self):
        pass

    def isatty(self):
        return True

    def fileno(self):
        return 99

    @property
    def text(self):
        return "".join(self.parts)


@pytest.fixture
def term(monkeypatch):
    size = {"v": Size(100, 40)}
    monkeypatch.setattr(os, "get_terminal_size", lambda fd=None: size["v"])
    monkeypatch.setattr(os, "tcgetpgrp", lambda fd: os.getpgrp())
    monkeypatch.setenv("GOBLIN_DEBUG", "0")
    return size


ENV = {"TERM": "xterm-256color"}


def run(mood_at, hook=None, head=HEAD):
    """Play with a fake sleep; `hook(tick)` runs after each tick and may raise."""
    out, ticks = FakeOut(), []

    def sleep(t):
        ticks.append(t)
        if len(ticks) > 100:
            pytest.fail("play did not stop")      # a BaseException: play does not catch it
        if hook:
            hook(len(ticks))

    animate.play(lambda: (mood_at(len(ticks)), head), out, ENV, sleep=sleep)
    return out, ticks


def stop_at(n):
    def hook(i):
        if i == n:
            raise KeyboardInterrupt
    return hook


def test_ctrl_c_erases_the_block(term):
    out, ticks = run(lambda i: "panic", stop_at(5))
    assert len(ticks) == 5 and set(ticks) == {animate.TICK}
    assert out.text.endswith(sprites.RESET + animate.UP + "\x1b[J")
    assert out.text.count(animate.HIDE) == 5              # panic changes every tick


def test_unchanged_block_is_not_written_again(term):
    out, _ = run(lambda i: "ok", stop_at(10))
    assert out.text.count(animate.HIDE) == 1
    assert out.text.count(animate.SHOW) == 2              # the frame, and once more in the erase


def test_every_frame_hides_and_shows_the_cursor_inside_one_write(term):
    out, _ = run(lambda i: "panic", stop_at(4))
    frames = out.parts[:-1]
    assert len(frames) == 4
    assert all(f.startswith(animate.HIDE) and f.endswith(animate.SHOW) for f in frames)
    assert not frames[0].count(animate.UP) and all(animate.UP in f for f in frames[1:])


def test_a_new_mood_restarts_its_loop(term):
    out, ticks = run(lambda i: "ok" if i < 3 else "panic", stop_at(7))
    assert out.text.count(animate.HIDE) == 1 + 4          # ok once, then four panic frames


def test_the_text_stays_put_while_the_goblin_shakes(term):
    out, _ = run(lambda i: "panic", stop_at(2))
    f0, f1 = out.parts[0], out.parts[1]
    t0 = [l for l in f0.split("\n") if "mood" in l][0]
    t1 = [l for l in f1.split("\n") if "mood" in l][0]
    assert cells(t0)[16 + 2:].strip() == cells(t1)[16 + 2:].strip()
    assert t1.split("\x1b[K")[1].startswith(" " * 1 + "mood")   # one cell right, text after a 1-space gap


def test_too_narrow_or_short_never_plays(term):
    term["v"] = Size(30, 40)
    out, ticks = run(lambda i: "ok")
    assert out.text == "" and ticks == []
    term["v"] = Size(100, 8)
    out, ticks = run(lambda i: "ok")
    assert out.text == "" and ticks == []
    term["v"] = Size(100, 9)
    out, _ = run(lambda i: "ok", stop_at(1))
    assert animate.HIDE in out.text


def test_no_sprite_without_colour(term):
    out = FakeOut()
    animate.play(lambda: ("ok", HEAD), out, {"TERM": "xterm-256color", "NO_COLOR": "1"}, sleep=stop_at(1))
    assert out.text == ""


def test_window_shrinks_while_playing(term):
    def hook(i):
        if i == 3:
            term["v"] = Size(30, 40)
    out, ticks = run(lambda i: "panic", hook)
    assert len(ticks) == 3
    assert out.text.endswith(animate.UP + "\x1b[J")


def test_not_in_the_foreground_stops(term, monkeypatch):
    monkeypatch.setattr(os, "tcgetpgrp", lambda fd: os.getpgrp() + 1)
    out, ticks = run(lambda i: "ok")
    assert out.text == "" and ticks == []


def test_error_in_the_loop_still_erases(term):
    def hook(i):
        if i == 2:
            raise RuntimeError("boom")
    out, ticks = run(lambda i: "panic", hook)
    assert len(ticks) == 2 and out.text.endswith("\x1b[J")


def test_resume_draws_a_new_block_below(term):
    import signal

    def hook(i):
        if i == 2:
            signal.raise_signal(signal.SIGCONT)
    before = signal.getsignal(signal.SIGCONT)

    def both(i):
        hook(i)
        stop_at(4)(i)
    out, _ = run(lambda i: "ok", both)
    assert out.text.count(animate.HIDE) == 2
    assert animate.UP not in out.parts[1]                  # the second block has no cursor-up
    assert signal.getsignal(signal.SIGCONT) == before      # the handler is put back


def test_stopping_after_a_resume_does_not_erase_the_shells_lines(term):
    import signal

    def hook(i):
        if i == 2:
            signal.raise_signal(signal.SIGCONT)
            raise KeyboardInterrupt
    out, _ = run(lambda i: "ok", hook)
    assert animate.UP not in out.text and "\x1b[J" not in out.text
    assert out.text.endswith(animate.SHOW + sprites.RESET)


def test_debug_traceback_comes_after_the_erase(term, monkeypatch):
    out = FakeOut()
    monkeypatch.setattr("sys.stderr", out)

    def sleep(t):
        raise RuntimeError("boom")
    animate.play(lambda: ("ok", HEAD), out, dict(ENV, GOBLIN_DEBUG="1"), sleep=sleep)
    assert "RuntimeError: boom" in out.text.split("\x1b[J")[-1]
