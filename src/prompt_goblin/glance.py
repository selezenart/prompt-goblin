"""Garden glance, hot path: os/json only. Reads new `garden` events and picks a side."""
from __future__ import annotations

import json
import os

_MAX_READ = 8192
_DAY = 86400
_CHANGES = ("grow", "wilt", "replant")
_TS_MAX = 40


def _safe_ts(ts):
    """Short printable-ASCII string or "" (the log is shared: nothing else may reach the terminal)."""
    if isinstance(ts, str) and len(ts) <= _TS_MAX and all(" " <= c <= "~" for c in ts):
        return ts
    return ""


def _iso_epoch(s):
    """'YYYY-MM-DDTHH:MM:SS[.f][Z|+HH:MM]' -> epoch float, or None. Naive times count as UTC. No imports."""
    try:
        if len(s) < 19 or s[4] != "-" or s[7] != "-" or s[10] not in "T " or s[13] != ":" or s[16] != ":":
            return None
        y, mo, d = int(s[0:4]), int(s[5:7]), int(s[8:10])
        h, mi, sec = int(s[11:13]), int(s[14:16]), int(s[17:19])
        rest, off = s[19:], 0
        if rest[:1] == ".":
            i = 1
            while i < len(rest) and rest[i].isdigit():
                i += 1
            rest = rest[i:]
        if rest == "Z":
            rest = ""
        if rest:
            if rest[0] not in "+-" or len(rest) != 6 or rest[3] != ":":
                return None
            off = (int(rest[1:3]) * 3600 + int(rest[4:6]) * 60) * (1 if rest[0] == "+" else -1)
        if not (1 <= mo <= 12 and 1 <= d <= 31 and h < 24 and mi < 60 and sec < 61):
            return None
        yy = y - (mo <= 2)
        era = yy // 400
        yoe = yy - era * 400
        doy = (153 * (mo + (-3 if mo > 2 else 9)) + 2) // 5 + d - 1
        doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
        days = era * 146097 + doe - 719468
        return float(days * _DAY + h * 3600 + mi * 60 + sec - off)
    except Exception:
        return None


_COORD_MAX = 1e9    # no screen is this big; also keeps huge ints out of float math


def _coord(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or x != x or x in (float("inf"), float("-inf")):
        return None
    return x


def _pos(v):
    """A screen coordinate from the log: finite, and not absurdly large."""
    v = _coord(v)
    return v if v is not None and abs(v) <= _COORD_MAX else None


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
    if not isinstance(data, dict) or data.get("change") not in _CHANGES:
        return None
    return {"change": data["change"], "x": _pos(data.get("x")), "y": _pos(data.get("y")),
            "ts": _safe_ts(obj.get("ts"))}


def read_garden(path, cursor, seen_ts=None):
    """Returns (newest valid garden event or None, new cursor [inode, offset]).

    Unchanged file (same inode and size): one stat, no open. No cursor: jumps to the end,
    nothing is replayed. A new inode or a shrunk file (the log was trimmed): with `seen_ts`
    (state["garden_seen_ts"], a float epoch = time.time() when cmd_prompt last took a glance
    event) the new file is read from its start (last 8 KB) and events with ts <= seen_ts are
    skipped, so an event written around a trim is not lost and none replays; without
    `seen_ts` the cursor just jumps to the end. `seen_ts <= 0` means no history: jump to the
    end too. On a trim re-read, events more than 24 h older than the new file's mtime are
    dropped, so an old event never replays. A missing file gives (None, None).
    """
    try:
        s = os.stat(path)
    except OSError:
        return None, None
    ino, size = s.st_ino, s.st_size
    ok = (isinstance(cursor, (list, tuple)) and len(cursor) == 2
          and all(isinstance(c, int) and not isinstance(c, bool) for c in cursor))
    if not ok:
        return None, [ino, size]
    if cursor[0] != ino or size < cursor[1]:
        if (seen_ts is None or isinstance(seen_ts, bool) or not isinstance(seen_ts, (int, float))
                or seen_ts <= 0):  # 0.0 = no history: never replay old events
            return None, [ino, size]
        cursor = [ino, 0]  # trimmed: re-read the new file, dropping what was already seen
    else:
        seen_ts = None
    floor = s.st_mtime - _DAY  # trim re-read: events older than a day before the trim never replay
    off = cursor[1]
    if off == size:
        return None, [ino, size]
    start = max(off, size - _MAX_READ)
    skipped = start > off
    try:
        fd = os.open(path, os.O_RDONLY)
        try:
            os.lseek(fd, start - 1 if skipped else start, os.SEEK_SET)  # one byte back: is start a line start?
            buf = os.read(fd, size - start + (1 if skipped else 0))
        finally:
            os.close(fd)
    except OSError:
        return None, [ino, off]
    if skipped:
        cut = buf[:1] != b"\n"  # False: start fell exactly on a line start, keep the first line
        buf = buf[1:]
    else:
        cut = False
    end = buf.rfind(b"\n") + 1
    if end == 0:
        return None, [ino, size if skipped else off]
    lines = buf[:end].split(b"\n")
    if cut:
        lines = lines[1:]  # the first line is cut in the middle
    latest = None
    for raw in lines:
        if b'"garden"' not in raw:
            continue
        got = _parse(raw.decode("utf-8", "replace"))
        if got is not None and seen_ts is not None:
            t = _iso_epoch(got["ts"])
            if t is None or t <= seen_ts or t < floor:
                got = None
        if got is not None:
            latest = got
    return latest, [ino, start + end]


def side_for(win, gx, gy, plant_side, now=None):
    """"left" or "right": where the plant is, seen from the terminal window.

    With `now` (epoch seconds) a cached window whose `ts` is missing or older than 24 h
    gives the plant_side default. Callers should always pass it.
    """
    default = "left" if plant_side == "left" else "right"
    try:
        if now is not None:
            wts = _coord(win.get("ts"))
            if wts is None or not (-300 <= now - wts <= _DAY):  # missing, stale, or from the future
                return default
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
