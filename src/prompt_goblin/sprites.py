"""The 16x16 goblin as terminal cells, for `goblin status` only (never on the prompt path).

The rects are the same as the demo's sprites.js (tests/data/sprites.js is a copy; a test compares them).
Two pixels, top and bottom, make one cell: a lower half block, or a space with a background.
The upper half block is never used: with line spacing above 1.0 (macOS Terminal) it starts below the top
of the cell and the background shows as a dark line. Cell backgrounds have no such gap.
The lower half block can also end a hair above the bottom of its cell, and the cell background shows there
as a thin line. TERMINAL changes the outline and the chin so that they need no half blocks.
"""
from __future__ import annotations

import os

SIZE = 16
INK, WHITE, MUTE = "#1b1424", "#ffffff", "#b9a9c6"

FIXED = (
    (0, 5, 3, 2, "#8fd14f"), (13, 5, 3, 2, "#8fd14f"),
    (1, 4, 2, 1, "#8fd14f"), (13, 4, 2, 1, "#8fd14f"),
    (3, 3, 10, 10, "#a6e25b"),
    (3, 12, 10, 1, "#6aa33a"),
    (4, 3, 8, 1, "#c6f04a"),
    (4, 13, 8, 3, "#5b3f7a"),
)

FACES = {
    "ok": ((5, 6, 2, 2, INK), (9, 6, 2, 2, INK), (7, 10, 2, 1, INK)),
    "happy": ((5, 7, 2, 1, INK), (9, 7, 2, 1, INK), (6, 10, 4, 1, INK), (5, 9, 1, 1, INK),
              (10, 9, 1, 1, INK)),
    "sad": ((5, 7, 2, 1, INK), (9, 7, 2, 1, INK), (5, 8, 1, 2, "#7fd4ff"),
            (6, 10, 4, 1, INK), (5, 11, 1, 1, INK), (10, 11, 1, 1, INK)),
    "panic": ((4, 5, 3, 3, WHITE), (9, 5, 3, 3, WHITE), (5, 6, 1, 1, INK), (10, 6, 1, 1, INK),
              (6, 10, 4, 2, INK)),
    "sleepy": ((5, 7, 2, 1, INK), (9, 7, 2, 1, INK), (7, 10, 2, 1, INK),
               (13, 0, 2, 1, MUTE), (14, 1, 1, 1, MUTE), (14, 2, 2, 1, MUTE)),
    "love": ((4, 5, 1, 1, "#ff5d73"), (6, 5, 1, 1, "#ff5d73"), (4, 6, 3, 1, "#ff5d73"), (5, 7, 1, 1, "#ff5d73"),
             (9, 5, 1, 1, "#ff5d73"), (11, 5, 1, 1, "#ff5d73"), (9, 6, 3, 1, "#ff5d73"), (10, 7, 1, 1, "#ff5d73"),
             (7, 10, 2, 1, INK), (6, 9, 1, 1, INK), (9, 9, 1, 1, INK)),
    "snort": ((6, 7, 1, 1, INK), (9, 5, 3, 3, WHITE), (10, 6, 1, 1, INK), (7, 10, 2, 1, INK),
              (13, 9, 1, 1, MUTE), (14, 8, 1, 1, MUTE)),
}

# The only differences from sprites.js, as (x, y, w, h, colour or None for empty), drawn last: the head
# is one pixel taller (a thicker bright strip), the ear tips start and the ears end one pixel
# lower, the chin loses its two corners, and its shadow is two pixels thick.
TERMINAL = (
    (3, 2, 10, 1, "#a6e25b"), (4, 2, 8, 1, "#c6f04a"),
    (0, 5, 1, 1, None), (15, 5, 1, 1, None),
    (0, 7, 3, 1, "#8fd14f"), (13, 7, 3, 1, "#8fd14f"),
    (3, 12, 1, 1, None), (12, 12, 1, 1, None),
    (4, 13, 8, 1, "#6aa33a"),
)

# Terminal-only faces, used when `_grid` gets no face: the sleepy "z" as two whole-cell steps
# (top-left pair, lower-right pair), so rows 0-3 at x13-15 hold no half block.
TERMINAL_FACES = {
    "sleepy": ((5, 7, 2, 1, INK), (9, 7, 2, 1, INK), (7, 10, 2, 1, INK),
               (13, 0, 2, 2, MUTE), (14, 2, 2, 2, MUTE)),
}

# The garden glance (T35): wide eyes with the pupils on the plant's side, the mouth one pixel that way. Drawn looking
# right; left is the mirror image. The eyes fill whole cells (rows 6-7), so they need no half block.
_LOOK = ((5, 6, 3, 2, WHITE), (9, 6, 3, 2, WHITE), (6, 6, 2, 2, INK), (10, 6, 2, 2, INK))
_GLANCE = {
    "happy": _LOOK + ((7, 10, 4, 1, INK), (6, 9, 1, 1, INK), (11, 9, 1, 1, INK)),
    "worry": _LOOK + ((7, 10, 4, 1, INK), (6, 11, 1, 1, INK), (11, 11, 1, 1, INK)),
    "ok": _LOOK + ((8, 10, 2, 1, INK),),
}


def _mirror(face):
    return tuple((SIZE - x - w, y, w, h, c) for x, y, w, h, c in face)


for _kind, _face in _GLANCE.items():
    TERMINAL_FACES["glance_%s_right" % _kind] = _face
    TERMINAL_FACES["glance_%s_left" % _kind] = _mirror(_face)

XTERM = {
    "#8fd14f": 113, "#a6e25b": 149, "#6aa33a": 71, "#c6f04a": 191, "#5b3f7a": 54,
    "#1b1424": 234, "#ffffff": 231, "#7fd4ff": 117, "#ff5d73": 203, "#b9a9c6": 146,
}

GAP = 2
TEXT_ROWS = (3, 4)   # 0-based sprite rows that carry the mood and counters lines
ESC = "\x1b"
RESET = ESC + "[0m"


def color_level(env) -> int:
    """0 = no sprite, 256 = 256-colour table, 24 = 24-bit. Environment only (design-t26 section 3)."""
    if env.get("NO_COLOR"):
        return 0
    term = env.get("TERM") or ""
    if term in ("", "dumb"):
        return 0
    colorterm = env.get("COLORTERM") or ""
    screen = term.startswith("screen") and not env.get("TMUX")
    if colorterm in ("truecolor", "24bit") and not screen:
        return 24
    if "256color" in term:
        return 256
    return 0


def _grid(mood: str, face=None):
    face = face if face is not None else TERMINAL_FACES.get(mood) or FACES.get(mood, FACES["ok"])
    grid = [[None] * SIZE for _ in range(SIZE)]
    for x, y, w, h, c in FIXED + face + TERMINAL:
        for j in range(y, y + h):
            for i in range(x, x + w):
                grid[j][i] = c
    return grid


def _sgr(color, level: int, kind: int) -> str:
    """Parameter string for foreground (38) or background (48)."""
    if level == 256:
        return "%d;5;%d" % (kind, XTERM[color])
    return "%d;2;%d;%d;%d" % (kind, int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))


def rows(mood: str, level: int, face=None) -> list:
    """8 strings of 16 cells; each ends with a reset. Unknown mood draws the ok face.
    `face` replaces the mood's own face rects (animation frames)."""
    grid = _grid(mood, face)
    out = []
    for r in range(SIZE // 2):
        top, bot = grid[2 * r], grid[2 * r + 1]
        parts, cur = [], None
        for x in range(SIZE):
            t, b = top[x], bot[x]
            if t is None and b is None:
                ch, fg, bg = " ", None, None
            elif t is None:
                ch, fg, bg = "\u2584", b, None
            elif b is None:
                ch, fg, bg = "\u2584", None, t   # drawn in reverse video: see below
            elif t == b:
                ch, fg, bg = " ", None, t
            else:
                ch, fg, bg = "\u2584", b, t
            style = (ch == "\u2584" and fg is None, fg, bg)
            if style != cur:
                if fg is None and bg is None:
                    parts.append(RESET)
                elif style[0]:
                    # only the top pixel: the swap fills the cell with its colour, and the lower half
                    # block takes the terminal's own background colour
                    parts.append(ESC + "[0;7;" + _sgr(bg, level, 38) + "m")
                else:
                    p = [] if fg is None else [_sgr(fg, level, 38)]
                    if bg is not None:
                        p.append(_sgr(bg, level, 48))
                    parts.append(ESC + "[0;" + ";".join(p) + "m")
                cur = style
            parts.append(ch)
        parts.append(RESET)
        out.append("".join(parts))
    return out


def fit(head: list, out, env):
    """The colour level if the sprite can be drawn beside `head` on `out`, else None:
    no colour, not encodable, too narrow."""
    level = color_level(env)
    if not level:
        return None
    try:
        "\u2584".encode(getattr(out, "encoding", None) or "ascii")
        cols = os.get_terminal_size(out.fileno()).columns
    except (UnicodeError, LookupError, OSError, ValueError, AttributeError):
        return None
    if SIZE + GAP + max([len(s) for s in head] or [0]) > cols:
        return None
    return level


def beside(mood: str, head: list, out, env):
    """The 8 sprite rows with `head` (two lines) at rows 4-5, or None: no colour, not encodable, too narrow."""
    level = fit(head, out, env)
    if level is None:
        return None
    res = rows(mood, level)
    for row, text in zip(TEXT_ROWS, head):
        res[row] = res[row] + " " * GAP + text
    return res
