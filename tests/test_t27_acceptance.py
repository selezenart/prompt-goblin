"""T27a gaps, checked against the real `goblin` script with the real 0.2 s tick (isolated HOME/XDG).

Output is drained continuously (the tty drops unread output on Ctrl-C). Children are killed and reaped
in a finally block. No test depends on exact timing.
"""
from __future__ import annotations

import json
import os
import re
import signal
import sys
import time
from pathlib import Path

import pytest

pexpect = pytest.importorskip("pexpect")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_status_animate import HIDE, SHOW, screen  # noqa: E402

GOBLIN = Path(sys.executable).parent / "goblin"
pytestmark = pytest.mark.skipif(not GOBLIN.exists(), reason="no installed goblin script")


@pytest.fixture
def env(tmp_path):
    (tmp_path / "home").mkdir()
    state = tmp_path / "state" / "prompt-goblin"
    state.mkdir(parents=True)
    (state / "state.json").write_text(json.dumps({"v": 1, "mood": "panic", "mood_age": 1}))
    return {
        "HOME": str(tmp_path / "home"), "PATH": "/usr/bin:/bin", "TERM": "xterm-256color", "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1", "XDG_STATE_HOME": str(tmp_path / "state"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_DATA_HOME": str(tmp_path / "data"),
        "USELESS_FRIENDS_EVENTS": str(tmp_path / "events.jsonl"), "GIT_CEILING_DIRECTORIES": str(tmp_path),
    }


def spawn(env, *args):
    return pexpect.spawn(str(GOBLIN), ["status"] + list(args), env=env, encoding="utf-8",
                         dimensions=(40, 100), timeout=20)


def drain(child, secs):
    """Read for `secs` seconds; stops early at EOF."""
    buf, end = "", time.time() + secs
    while time.time() < end:
        try:
            buf += child.read_nonblocking(65536, timeout=0.05)
        except pexpect.TIMEOUT:
            pass
        except pexpect.EOF:
            break
    return buf


def frames(child, n):
    """Read until n whole frames are out (no fixed wait: Python may start slowly)."""
    buf = ""
    for _ in range(n):
        child.expect_exact(SHOW)
        buf += child.before + child.after
    return buf


def run(env, *args, after=0.0, wait=1):
    """Start, wait for `wait` frames and `after` seconds, then Ctrl-C, read to the end. Returns (output, child)."""
    child = spawn(env, *args)
    try:
        out = frames(child, wait) + drain(child, after)
        child.sendintr()
        out += child.read()
        child.close()
    finally:
        child.close(force=True)
    return out, child


def _plain(env):
    child = spawn(env)
    try:
        out = child.read()
        child.close()
    finally:
        child.close(force=True)
    return out


def test_real_tick_moves_and_ends_like_plain_status(env):
    want = screen(_plain(env))[0]
    out, child = run(env, "--animate", wait=4)       # panic shakes every tick
    assert out.count(HIDE) >= 4
    rows, cursor = screen(out)
    assert child.exitstatus == 0 and cursor and rows == want


@pytest.mark.parametrize("delay", (0, 0.1, 0.25))
def test_ctrl_c_soon_after_the_first_frame(env, delay):
    want = screen(_plain(env))[0]
    out, child = run(env, "--animate", after=delay)
    rows, cursor = screen(out)
    assert child.exitstatus == 0 and cursor and rows == want
    assert "Traceback" not in out


@pytest.mark.parametrize("sig", (signal.SIGTERM, signal.SIGHUP, signal.SIGKILL))
def test_signals_leave_the_cursor_visible(env, sig):
    child = spawn(env, "--animate")
    try:
        out = frames(child, 1)
        child.kill(sig)
        out += drain(child, 5)                       # ends at EOF
        child.close()
    finally:
        child.close(force=True)
    assert child.signalstatus == sig and screen(out)[1]
    assert out.rfind(SHOW) > out.rfind(HIDE) >= 0


@pytest.mark.parametrize("extra", ({"NO_COLOR": "1"}, {"TERM": "dumb"}, {"PYTHONUTF8": "0", "PYTHONIOENCODING": "latin-1"}))
def test_no_sprite_cases_print_plain_status_at_once(env, extra):
    env.update(extra)
    want = _plain(env)
    t = time.time()
    child = spawn(env, "--animate")
    try:
        out = child.read()
        child.close()
    finally:
        child.close(force=True)
    assert out == want and child.exitstatus == 0 and HIDE not in out
    assert time.time() - t < 5                       # it ended by itself, nobody pressed Ctrl-C


def test_creates_nothing_new_on_disk(env, tmp_path):
    def tree():
        return sorted((str(p.relative_to(tmp_path)), p.stat().st_size, p.stat().st_mtime_ns)
                      for p in tmp_path.rglob("*"))
    before = tree()
    run(env, "--animate", wait=3)
    assert tree() == before
