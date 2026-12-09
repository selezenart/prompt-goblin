"""Writer and reader for the shared useless-friends event log (contract v1)."""
from __future__ import annotations

import json
import os

SOURCE = "prompt-goblin"
MAX_LINE_BYTES = 4095
TRIM_AT_BYTES = 1_048_576
KEEP_LINES = 2000
TAIL_BYTES = 65536
KNOWN_EVENTS = ("command", "norminette", "commit", "mood")
_MARGIN = 16


def events_path():
    p = os.environ.get("USELESS_FRIENDS_EVENTS")
    if p:
        return p
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "useless-friends", "events.jsonl")


def now_ts():
    from datetime import datetime
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _dump(obj):
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def _cut_utf8(raw, limit):
    """Cut bytes to at most `limit` bytes without splitting a UTF-8 sequence."""
    if limit <= 0:
        return ""
    return raw[:limit].decode("utf-8", "ignore")


def make_line(event, data, ts=None):
    obj = {"v": 1, "ts": ts or now_ts(), "source": SOURCE, "event": event, "data": data}
    line = _dump(obj)
    if len(line) <= MAX_LINE_BYTES:
        return line
    msg = data.get("message") if isinstance(data, dict) else None
    if not isinstance(msg, str):
        return None
    over = len(line) - MAX_LINE_BYTES
    raw = msg.encode("utf-8")
    keep = max(0, len(raw) - over - _MARGIN)
    # JSON escapes may make the cut string longer than its raw bytes; shrink until it fits.
    while True:
        d = dict(data)
        d["message"] = _cut_utf8(raw, keep)
        obj["data"] = d
        line = _dump(obj)
        if len(line) <= MAX_LINE_BYTES:
            return line
        if keep == 0:
            return None
        keep = max(0, keep - max(1, len(line) - MAX_LINE_BYTES))


def _ensure_dir(d):
    if d and not os.path.isdir(d):
        try:
            os.makedirs(d, mode=0o700, exist_ok=True)
        except FileExistsError:
            pass


def append_event(event, data, path=None):
    try:
        line = make_line(event, data)
        if line is None:
            return False
        path = path or events_path()
        _ensure_dir(os.path.dirname(path))
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            st = os.fstat(fd)
            if st.st_uid == os.getuid() and st.st_mode & 0o077:
                os.fchmod(fd, 0o600)
            os.write(fd, line)
        finally:
            os.close(fd)
        return True
    except Exception:
        return False


def maybe_trim(path=None):
    try:
        path = path or events_path()
        if os.stat(path).st_size <= TRIM_AT_BYTES:
            return False
        import fcntl
        import tempfile
        lfd = os.open(path + ".lock", os.O_WRONLY | os.O_CREAT, 0o600)
        try:
            try:
                fcntl.flock(lfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return False
            if os.stat(path).st_size <= TRIM_AT_BYTES:
                return False
            with open(path, "rb") as f:
                lines = f.read().splitlines(True)
            keep = lines[-KEEP_LINES:]
            if keep and not keep[-1].endswith(b"\n"):
                keep[-1] += b"\n"
            tfd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", prefix=".events-")
            try:
                os.fchmod(tfd, 0o600)
                with os.fdopen(tfd, "wb") as t:
                    t.write(b"".join(keep))
                os.replace(tmp, path)
            except Exception:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
            return True
        finally:
            os.close(lfd)
    except Exception:
        return False


def read_recent(n, path=None):
    try:
        path = path or events_path()
        with open(path, "rb") as f:
            size = f.seek(0, os.SEEK_END)
            start = max(0, size - TAIL_BYTES)
            f.seek(start)
            buf = f.read()
        lines = buf.split(b"\n")
        if start > 0:
            lines = lines[1:]  # first line may be cut
        out = []
        for raw in lines:
            try:
                o = json.loads(raw.decode("utf-8"))
            except Exception:
                continue
            if not isinstance(o, dict) or o.get("v") != 1 or o.get("source") != SOURCE:
                continue
            if o.get("event") not in KNOWN_EVENTS or not isinstance(o.get("data"), dict):
                continue
            out.append(o)
        return out[-n:] if n > 0 else []
    except Exception:
        return []
