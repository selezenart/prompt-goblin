"""T26a acceptance gaps found by the tester: the real CLI's pixels checked against the demo's sprites.js
(parsed here on its own, not through sprites.py), and a few edges the other T26 tests do not reach."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

pexpect = pytest.importorskip("pexpect")

from prompt_goblin import sprites  # noqa: E402

REAL = Path(sys.executable).parent / "goblin"
JS = Path(__file__).resolve().parent / "data" / "sprites.js"
SGR = re.compile(r"\x1b\[([0-9;]*)m")
CSI = re.compile(r"\x1b\[[0-9;]*m")

# design-t26 section 4, typed again here on purpose
INDEX = {"#8fd14f": 113, "#a6e25b": 149, "#6aa33a": 71, "#c6f04a": 191, "#5b3f7a": 54,
         "#1b1424": 234, "#ffffff": 231, "#7fd4ff": 117, "#ff5d73": 203, "#b9a9c6": 146}
CONSTS = {"INK": "#1b1424", "WHITE": "#ffffff", "MUTE": "#b9a9c6"}
RECT = re.compile(r"\[(\d+), (\d+), (\d+), (\d+), ('#[0-9a-f]{6}'|[A-Z]+)\]")


def _rects(src):
    return [(int(x), int(y), int(w), int(h), CONSTS.get(c, c.strip("'"))) for x, y, w, h, c in RECT.findall(src)]


def _js_grid(mood):
    text = JS.read_text(encoding="utf-8")
    fixed_src, sprites_src = text.split("var sprites = {")
    face_src = re.search(r"(?m)^\s+%s: (\[\[.*?\]\])" % mood, sprites_src, re.S).group(1)
    grid = [[None] * 16 for _ in range(16)]
    for x, y, w, h, c in _rects(fixed_src) + _rects(face_src):
        for j in range(y, y + h):
            for i in range(x, x + w):
                grid[j][i] = c
    return grid


def _terminal_grid(mood):
    """sprites.js plus the only allowed differences (design-t26 section 4)."""
    grid = _js_grid(mood)
    for x in (0, 1, 2, 13, 14, 15):
        assert grid[7][x] is None
        grid[7][x] = "#8fd14f"
    grid[12][3] = grid[12][12] = None
    assert grid[2][3:13] == [None] * 10
    grid[2][3:13] = ["#a6e25b"] + ["#c6f04a"] * 8 + ["#a6e25b"]
    grid[5][0] = grid[5][15] = None
    grid[13][4:12] = ["#6aa33a"] * 8
    if mood == "sleepy":                      # T29 (design-t29 section 1.5): the z is two whole-cell steps
        for y, xs in ((0, (13, 14)), (1, (13, 14)), (2, (14, 15)), (3, (14, 15))):
            grid[y][13:16] = [None] * 3
            for x in xs:
                grid[y][x] = "#b9a9c6"
    return grid


def _decode(lines, level):
    """First 16 cells of 8 terminal rows -> 16x16 of '#rrggbb' or None. Rejects any other escape code."""
    grid = [[None] * 16 for _ in range(16)]
    back = {v: k for k, v in INDEX.items()}
    for r, line in enumerate(lines):
        fg = bg = None
        rev = False
        col = i = 0
        while i < len(line) and col < 16:
            m = SGR.match(line, i)
            if m:
                p = [int(n) if n else 0 for n in m.group(1).split(";")]
                k = 0
                while k < len(p):
                    if p[k] == 0:
                        fg = bg = None
                        rev = False
                        k += 1
                        continue
                    if p[k] == 7:
                        rev = True
                        k += 1
                        continue
                    kind = p[k]
                    assert kind in (38, 48), p
                    if level == 256:
                        assert p[k + 1] == 5, p
                        val, k = back[p[k + 2]], k + 3
                    else:
                        assert p[k + 1] == 2, p
                        val, k = "#%02x%02x%02x" % tuple(p[k + 2:k + 5]), k + 5
                    if kind == 38:
                        fg = val
                    else:
                        bg = val
                i = m.end()
                continue
            ch = line[i]
            i += 1
            ink, paper = (bg, fg) if rev else (fg, bg)
            if ch == " ":
                top = bot = paper
            elif ch == "\u2584":
                top, bot = paper, ink
            else:
                raise AssertionError("unexpected character %r" % ch)
            grid[2 * r][col], grid[2 * r + 1][col] = top, bot
            col += 1
        assert col == 16
    return grid


@pytest.fixture
def env(tmp_path):
    (tmp_path / "home").mkdir()
    (tmp_path / "cwd").mkdir()
    return {
        "HOME": str(tmp_path / "home"), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "TERM": "xterm-256color",
        "PYTHONUTF8": "1", "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_DATA_HOME": str(tmp_path / "data"), "USELESS_FRIENDS_EVENTS": str(tmp_path / "events.jsonl"),
        "GIT_CEILING_DIRECTORIES": str(tmp_path), "_cwd": str(tmp_path / "cwd"),
    }


def put_state(env, **kw):
    d = Path(env["XDG_STATE_HOME"]) / "prompt-goblin"
    d.mkdir(parents=True, exist_ok=True)
    st = {"v": 1, "mood": "ok", "mood_age": 0, "counters": {"commands": 0, "fails": 0, "commits": 0, "pets": 0}}
    st.update(kw)
    (d / "state.json").write_text(kw.get("_raw") or json.dumps(st), encoding="utf-8")


def pty(env, cols=100, rows=40, argv=None, drop=()):
    e = {k: v for k, v in env.items() if k != "_cwd" and k not in drop}
    argv = argv or [str(REAL), "status"]
    child = pexpect.spawn(argv[0], argv[1:], env=e, cwd=env["_cwd"], encoding="utf-8",
                          dimensions=(rows, cols), timeout=30)
    out = child.read()
    child.close()
    assert child.exitstatus == 0
    return out.replace("\r\n", "\n")


def is_sprite(out):
    return "\u2580" in out or "\u2584" in out or "\x1b[" in out


@pytest.mark.parametrize("level,colorterm", [(256, None), (24, "truecolor")])
@pytest.mark.parametrize("mood", ["ok", "happy", "sad", "panic", "sleepy", "love"])
def test_cli_pixels_equal_the_demo_rects_with_the_terminal_changes(env, mood, level, colorterm):
    put_state(env, mood=mood)
    if colorterm:
        env["COLORTERM"] = colorterm
    lines = pty(env).split("\n")
    assert _decode(lines[:8], level) == _terminal_grid(mood)
    assert all(ln.endswith("\x1b[0m") for ln in lines[:3] + lines[5:8])


@pytest.mark.parametrize("level", [256, 24])
def test_snort_and_unknown_pixels_equal_the_demo_rects(level):
    # snort is never stored (state._MOODS), so it is checked on the module; an unknown key draws ok
    assert _decode(sprites.rows("snort", level), level) == _terminal_grid("snort")
    assert _decode(sprites.rows("no-such-mood", level), level) == _terminal_grid("ok")


@pytest.mark.parametrize("mood", [None, "zzz", "snort", 5])
def test_unknown_or_unstorable_mood_in_state_shows_ok(env, mood):
    put_state(env, mood=mood)
    lines = pty(env).split("\n")
    assert _decode(lines[:8], 256) == _terminal_grid("ok")
    assert CSI.sub("", lines[3]).endswith("mood      ok (age 0)")


@pytest.mark.parametrize("raw", ["{{{ not json", "[1, 2]", "", "\x00\x00"])
def test_corrupt_state_still_draws_the_ok_goblin(env, raw):
    put_state(env, _raw=raw)
    out = pty(env)
    assert is_sprite(out) and CSI.sub("", out.split("\n")[3]).endswith("mood      ok (age 0)")


@pytest.mark.parametrize("cfg", ["][[ not toml\n", "\x00\x00\n", 'color = "false"\n', "color = 0\n"])
def test_corrupt_or_wrongly_typed_color_config_does_not_hide_the_goblin(env, tmp_path, cfg):
    d = tmp_path / "config" / "prompt-goblin"
    d.mkdir(parents=True)
    (d / "config.toml").write_text(cfg)
    assert is_sprite(pty(env))


@pytest.mark.parametrize("cols", [0, 1, 17, 18])
def test_tiny_or_unknown_width_gives_the_text_face(env, cols):
    out = pty(env, cols=cols)
    assert not is_sprite(out) and out.split("\n")[0].endswith("(o . o)")
    assert "last events: none" in out


def test_huge_counters_and_age_fall_back_to_text_face_when_they_do_not_fit(env):
    put_state(env, mood="happy", mood_age=10 ** 40,
              counters={"commands": 10 ** 30, "fails": 10 ** 18, "commits": 5, "pets": 1})
    narrow = pty(env, cols=80)
    assert not is_sprite(narrow)
    assert "commands=%d" % 10 ** 30 in narrow and "(age %d)" % 10 ** 40 in narrow
    wide = pty(env, cols=160)
    assert is_sprite(wide) and "commands=%d" % 10 ** 30 in CSI.sub("", wide)


def test_status_is_at_most_17_lines_with_five_events(env):
    ev = {"v": 1, "source": "prompt-goblin", "ts": "2026-12-20T10:02:00+01:00", "event": "command",
          "data": {"name": "make", "exit_code": 0, "duration_ms": 812}}
    Path(env["USELESS_FRIENDS_EVENTS"]).write_text((json.dumps(ev) + "\n") * 9)
    out = pty(env)
    assert is_sprite(out) and len(out.rstrip("\n").split("\n")) == 17


@pytest.mark.parametrize("extra,level", [
    ({"TERM": "screen-256color", "COLORTERM": "truecolor", "TMUX": "/x,1,0"}, 24),
    ({"TERM": "screen-256color", "COLORTERM": "truecolor"}, 256),
    ({"TERM": "tmux-256color", "COLORTERM": "truecolor", "TMUX": "/x,1,0"}, 24),
    ({"TERM": "xterm-256color", "NO_COLOR": ""}, 256),
    ({"COLUMNS": "10"}, 256),
])
def test_tmux_screen_and_empty_no_color_through_the_cli(env, extra, level):
    env.update(extra)
    out = pty(env)
    assert ("38;2;" in out) == (level == 24) and ("38;5;" in out) == (level == 256)


@pytest.mark.parametrize("extra", [{"NO_COLOR": "1"}, {"TERM": "dumb", "COLORTERM": "truecolor"},
                                   {"TERM": "xterm"}, {"TERM": "xterm-kitty"}, {"TERM": ""}])
def test_text_face_for_every_mood(env, extra):
    env.update(extra)
    for mood, face in (("ok", "(o . o)"), ("happy", "(^ v ^)"), ("sad", "(; _ ;)")):
        put_state(env, mood=mood)
        out = pty(env)
        assert not is_sprite(out)
        assert out.split("\n")[0] == "mood      %s (age 0)  %s" % (mood, face)


def _sh(env, tail):
    e = {k: v for k, v in env.items() if k != "_cwd"}
    e["PY"] = sys.executable
    return subprocess.run(["/bin/sh", "-c", '"$PY" -c "from prompt_goblin.cli import main; main([\'status\'])" ' + tail],
                          env=e, cwd=env["_cwd"], capture_output=True, timeout=60, stdin=subprocess.DEVNULL)


@pytest.mark.parametrize("tail", [">&-", "| head -c 1", "2>&-"])
def test_closed_stdout_and_broken_pipe_are_silent(env, tail):
    r = _sh(env, tail)
    assert r.returncode == 0 and r.stderr == b""


def test_closed_stdout_in_a_pty_exits_quietly(env):
    code = "from prompt_goblin.cli import main; main(['status'])"
    out = pty(env, argv=["/bin/sh", "-c", '"%s" -c "%s" >&-' % (sys.executable, code)])
    assert out == ""
