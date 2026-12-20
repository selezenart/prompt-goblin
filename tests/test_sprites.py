"""T26a: sprites.py against the committed copy of the demo's sprites.js, and the colour rules."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

from prompt_goblin import sprites

JS = Path(__file__).resolve().parent / "data" / "sprites.js"
CSI = re.compile(r"\x1b\[[0-9;]*m")


def _js_tables():
    text = JS.read_text(encoding="utf-8")
    consts = dict(re.findall(r"(\w+) = '(#[0-9a-fA-F]{6})'", text.split("var fixed")[0]))
    assert set(consts) == {"INK", "WHITE", "MUTE"}

    def to_json(src):
        src = src.replace("'", '"')
        src = re.sub(r"([A-Za-z]+):", r'"\1":', src)
        src = re.sub(r"\b(INK|WHITE|MUTE)\b", lambda m: '"%s"' % consts[m.group(1)], src)
        return json.loads(src)

    fixed = to_json(re.search(r"var fixed = (\[.*?\n  \]);", text, re.S).group(1))
    faces = to_json(re.search(r"var sprites = (\{.*?\n  \});", text, re.S).group(1))
    return fixed, faces


def test_rects_equal_the_committed_copy_of_sprites_js():
    fixed, faces = _js_tables()
    assert tuple(tuple(r) for r in fixed) == sprites.FIXED
    assert {k: tuple(tuple(r) for r in v) for k, v in faces.items()} == sprites.FACES
    assert len(faces) == 7 and "snort" in faces


@pytest.mark.parametrize("level", [256, 24])
@pytest.mark.parametrize("mood", sorted(sprites.FACES) + ["nonsense"])
def test_each_sprite_is_8_rows_of_16_cells_and_ends_reset(mood, level):
    out = sprites.rows(mood, level)
    assert len(out) == 8
    for row in out:
        assert row.endswith("\x1b[0m")
        assert len(CSI.sub("", row)) == 16
        assert set(CSI.sub("", row)) <= {" ", "\u2584"}   # no upper half block: gaps in macOS Terminal
        assert "\x1b" not in CSI.sub("", row)
        for seq in re.findall(r"\x1b\[([0-9;]*)m", row):
            if level == 256:
                assert re.fullmatch(r"0|0;(7;38;5;\d+|38;5;\d+|48;5;\d+|38;5;\d+;48;5;\d+)", seq), seq
            else:
                assert re.fullmatch(r"0|0;(7;38;2(;\d+){3}|38;2(;\d+){3}|48;2(;\d+){3}|38;2(;\d+){3};48;2(;\d+){3})", seq), seq


@pytest.mark.parametrize("mood", ["ok", "happy", "sad", "panic", "sleepy", "love"])
def test_outline_and_chin_need_no_half_blocks(mood):
    # a half block can leave a thin line at the bottom of its cell; only the face and the sleepy "z" use them
    grid = sprites._grid(mood)
    for r in range(8):
        for x in range(16):
            top, bot = grid[2 * r][x], grid[2 * r + 1][x]
            z = mood == "sleepy" and r < 2 and x >= 13
            face = 2 <= r <= 5 and 4 <= x <= 11 and top and bot
            assert top == bot or z or face, (mood, r, x)


def test_unknown_mood_draws_ok():
    assert sprites.rows("nonsense", 256) == sprites.rows("ok", 256)


def test_every_colour_is_in_the_table():
    used = {r[4] for r in sprites.FIXED} | {r[4] for f in sprites.FACES.values() for r in f}
    assert used <= set(sprites.XTERM)
    assert sprites.XTERM["#5b3f7a"] == 54
    assert all(16 <= v <= 255 for v in sprites.XTERM.values())


def test_only_sleepy_has_pixels_in_the_top_row():
    for mood in sprites.FACES:
        raw = sprites.rows(mood, 256)[0]          # T29: the z is whole cells, a background colour (146), no glyph
        assert bool(CSI.sub("", raw).strip() or "48;5;146" in raw) == (mood == "sleepy"), mood


def test_cell_rules():
    # ok at level 24: row 5 (pixel rows 10,11) has the mouth over the head: half block, both colours set
    r5 = sprites.rows("ok", 24)[5]
    assert "38;2;166;226;91;48;2;27;20;36m\u2584\u2584" in r5
    # head rows with equal colours top and bottom are spaces with a background, no half block
    r2 = sprites.rows("ok", 24)[2]
    assert " " in CSI.sub("", r2) and "48;2;166;226;91" in r2


CASES = [
    ({}, 0),
    ({"TERM": ""}, 0),
    ({"TERM": "dumb", "COLORTERM": "truecolor"}, 0),
    ({"TERM": "xterm-256color", "NO_COLOR": "1"}, 0),
    ({"TERM": "xterm-256color", "NO_COLOR": ""}, 256),
    ({"TERM": "xterm-256color"}, 256),
    ({"TERM": "xterm-256color", "COLORTERM": "truecolor"}, 24),
    ({"TERM": "xterm", "COLORTERM": "24bit"}, 24),
    ({"TERM": "xterm", "COLORTERM": "yes"}, 0),
    ({"TERM": "xterm"}, 0),
    ({"TERM": "linux"}, 0),
    ({"TERM": "screen-256color", "COLORTERM": "truecolor"}, 256),
    ({"TERM": "screen", "COLORTERM": "truecolor"}, 0),
    ({"TERM": "screen-256color", "COLORTERM": "truecolor", "TMUX": "/x,1,0"}, 24),
    ({"TERM": "tmux-256color", "COLORTERM": "truecolor"}, 24),
    ({"TERM": "xterm-kitty"}, 0),
]


@pytest.mark.parametrize("env,level", CASES)
def test_color_level(env, level):
    assert sprites.color_level(env) == level


class _Out:
    def __init__(self, enc, fd=0):
        self.encoding, self._fd = enc, fd

    def fileno(self):
        return self._fd


def test_beside_none_without_colour_or_encoding_or_terminal(monkeypatch):
    head = ["mood      ok (age 0)", "counters  commands=0 fails=0 commits=0 pets=0"]

    def wide(fd):
        if fd < 0:
            raise OSError("not a terminal")
        return os.terminal_size((200, 40))

    monkeypatch.setattr(sprites.os, "get_terminal_size", wide)
    assert len(sprites.beside("ok", head, _Out("utf-8"), {"TERM": "xterm-256color"})) == 8
    assert sprites.beside("ok", head, _Out("utf-8"), {"TERM": "dumb"}) is None
    assert sprites.beside("ok", head, _Out("latin-1"), {"TERM": "xterm-256color"}) is None
    assert sprites.beside("ok", head, _Out("utf-8", fd=-1), {"TERM": "xterm-256color"}) is None
