"""`goblin status --animate`: small moves for the status sprite (design-t27). Imported only for --animate."""
from __future__ import annotations

import os
import signal
import sys
import time

from . import sprites

TICK = 0.2
HEIGHT = 8                      # sprite rows
LIDS = sprites.FACES["sleepy"][:3]                                   # eyes closed, no "z"
DRY = sprites.FACES["sad"][:2] + sprites.FACES["sad"][3:]            # no tear
STILL = ((1, None, 0, 0),)
HOP = ((7, None, 0, 0), (1, None, 1, 0))
# mood -> loop of (ticks, face rects or None for the mood's own, rows up, cells right)
MOVES = {
    "ok": ((14, None, 0, 0), (1, LIDS, 0, 0)),
    "happy": HOP, "love": HOP,
    "sad": ((10, None, 0, 0), (4, DRY, 0, 0)),
    "panic": ((1, None, 0, 0), (1, None, 0, 1)),
    "sleepy": ((8, None, 0, 0), (5, LIDS, 0, 0)),
}
# The garden glance (T35): he hops when the plant grew, and blinks (same mouth) when it wilted or for anything else.
for _side in ("right", "left"):
    MOVES["glance_happy_" + _side] = HOP
    for _kind in ("worry", "ok"):
        _name = "glance_%s_%s" % (_kind, _side)
        MOVES[_name] = ((9, None, 0, 0), (1, LIDS[:2] + sprites.TERMINAL_FACES[_name][4:], 0, 0))
UP = "\r" + sprites.ESC + "[%dA" % HEIGHT
CLEAR_EOL = sprites.ESC + "[K"
HIDE, SHOW = sprites.ESC + "[?25l", sprites.ESC + "[?25h"


def frame(mood: str, level: int, tick: int) -> tuple:
    """(8 sprite rows, cells right) for this tick of the mood's loop. Pure."""
    loop = MOVES.get(mood, STILL)
    t = tick % sum(m[0] for m in loop)
    for n, face, up, right in loop:
        if t < n:
            break
        t -= n
    res = sprites.rows(mood, level, face)
    return res[up:] + [" " * sprites.SIZE] * up, right


def _lines(rows: list, right: int, head: "Optional[list]") -> list:
    """`head=None`: rows 4-5 end with their pad but no text (the zsh hook adds the text, design-t32)."""
    text = dict(zip(sprites.TEXT_ROWS, ("", "") if head is None else head))
    return [" " * right + row + CLEAR_EOL + (" " * (sprites.GAP - right) + text[i] if i in text else "")
            for i, row in enumerate(rows)]


def _block(rows: list, right: int, head: list) -> str:
    return "".join(line + "\n" for line in _lines(rows, right, head))


def steps(mood: str, level: int, head: list) -> list:
    """One loop of the mood's moves as [(hundredths of a second, 8 lines)]. Pure (design-t31)."""
    loop = MOVES.get(mood, STILL)
    out, tick = [], 0
    for ticks, _face, _up, _right in loop:
        rows, right = frame(mood, level, tick)
        out.append((int(round(ticks * TICK * 100)), _lines(rows, right, head)))
        tick += ticks
    return out


def _playable(head: list, out, env):
    """The colour level, or None: no sprite, under 9 rows, or not in the foreground."""
    try:
        fd = out.fileno()
        if not out.isatty() or os.get_terminal_size(fd).lines <= HEIGHT or os.tcgetpgrp(fd) != os.getpgrp():
            return None
    except (OSError, ValueError, AttributeError):
        return None
    return sprites.fit(head, out, env)


def play(load, out, env, sleep=time.sleep) -> None:
    """Draw until Ctrl-C (or until it cannot play), then erase the block. `load()` -> (mood, head)."""
    last, mood, tick, resumed, error = None, None, 0, [], ""
    try:
        old = signal.signal(signal.SIGCONT, lambda *a: resumed.append(1))
    except (ValueError, OSError):
        old = None
    try:
        while True:
            new, head = load()
            level = _playable(head, out, env)
            if level is None:
                break
            if resumed:           # after Ctrl-Z and fg: a new block below the shell's lines
                del resumed[:]
                last = None
            if new != mood:
                mood, tick = new, 0
            rows, right = frame(mood, level, tick)
            block = _block(rows, right, head)
            if block != last:
                out.write(HIDE + (UP if last else "") + block + SHOW)
                out.flush()
                last = block
            tick += 1
            sleep(TICK)
    except KeyboardInterrupt:
        pass
    except Exception:
        if env.get("GOBLIN_DEBUG") == "1":
            import traceback

            error = traceback.format_exc()      # printed after the erase, or it would be erased too
    finally:
        if old is not None:
            signal.signal(signal.SIGCONT, old)
    if last:
        try:
            # SHOW again: on Ctrl-C the tty drops unread output, perhaps the end of a frame. After Ctrl-Z
            # the lines above the cursor are the shell's, so nothing is erased until a new block is drawn.
            out.write(SHOW + sprites.RESET + ("" if resumed else UP + sprites.ESC + "[J"))
            out.flush()
        except Exception:
            pass
    if error:
        sys.stderr.write(error)
