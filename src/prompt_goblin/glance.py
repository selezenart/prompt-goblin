"""Garden glance, hot path: os/json only. Reads new `garden` events and picks a side."""
from __future__ import annotations

import json
import os

_MAX_READ = 8192
_DAY = 86400


def _coord(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or x != x or x in (float("inf"), float("-inf")):
        return None
    return x


def _parse(line):
    """One log line -> {"change","x","y","ts"} or None."""
    try:
        obj = json.loads(line)
    except Exception:
        return None
    if not isinstance(obj, dict) or obj.get("event") != "garden" or obj.get("source") != "commit-garden":
        return None
    v = obj.get("v")
    if isinstance(v, bool) or not isinstance(v, int) or v > 1:
        return None
    data = obj.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("change"), str):
        return None
    ts = obj.get("ts")
    return {"change": data["change"], "x": _coord(data.get("x")), "y": _coord(data.get("y")),
            "ts": ts if isinstance(ts, str) else ""}


def read_garden(path, cursor):
    """Returns (newest valid garden event or None, new cursor [inode, offset]).

    Unchanged file (same inode and size): one stat, no open. No cursor, a new inode or a
    shrunk file: the cursor jumps to the end and nothing is replayed. A missing file gives
    (None, None).
    """
    try:
        s = os.stat(path)
    except OSError:
        return None, None
    ino, size = s.st_ino, s.st_size
    ok = (isinstance(cursor, (list, tuple)) and len(cursor) == 2
          and all(isinstance(c, int) and not isinstance(c, bool) for c in cursor))
    if not ok or cursor[0] != ino or size < cursor[1]:
        return None, [ino, size]
    off = cursor[1]
    if off == size:
        return None, [ino, size]
    start = max(off, size - _MAX_READ)
    try:
        fd = os.open(path, os.O_RDONLY)
        try:
            os.lseek(fd, start, os.SEEK_SET)
            buf = os.read(fd, size - start)
        finally:
            os.close(fd)
    except OSError:
        return None, [ino, off]
    skipped = start > off
    end = buf.rfind(b"\n") + 1
    if end == 0:
        return None, [ino, size if skipped else off]
    lines = buf[:end].split(b"\n")
    if skipped:
        lines = lines[1:]  # the first line is cut in the middle
    latest = None
    for raw in lines:
        if b'"garden"' not in raw:
            continue
        got = _parse(raw.decode("utf-8", "replace"))
        if got is not None:
            latest = got
    return latest, [ino, start + end]


def side_for(win, gx, gy, plant_side):
    """"left" or "right": where the plant is, seen from the terminal window."""
    default = "left" if plant_side == "left" else "right"
    try:
        wx, ww = _coord(win.get("x")), _coord(win.get("w"))
        gx = _coord(gx)
        if wx is None or ww is None or gx is None or _coord(gy) is None:
            return default
        dx = gx - (wx + ww / 2)
    except Exception:
        return default
    if dx > 0:
        return "right"
    if dx < 0:
        return "left"
    return default
