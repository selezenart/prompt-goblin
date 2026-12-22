"""State and config-cache file I/O. Hot path: json/os/time only, no typing import."""
from __future__ import annotations

import json
import os

from . import mood

DEFAULT_CONFIG = {
    "idle_minutes": 10,
    "mood_decay_prompts": 3,
    "commit_aliases": ["gc", "gcm"],
    "happy_commands": ["make", "cc", "gcc", "pytest", "norminette"],
    "log_commit_messages": True,
    "events": True,
    "color": True,
    "show_exit_badge": True,
    "plant_side": "right",
    "garden_glance": True,
    "greet": False,
    "redraw": False,
    "autostart": True,
}

DEFAULT_STATE = {
    "v": 1,
    "mood": "ok",
    "mood_age": 0,
    "last_prompt_ts": 0.0,
    "counters": {"commands": 0, "fails": 0, "commits": 0, "pets": 0},
    "last_segment": "",
    "garden_cursor": None,
    "glance": None,
    "garden_seen_ts": 0.0,  # float epoch: time.time() when a glance event was last taken (not the event's ISO ts)
}

_MOODS = tuple(m for m in mood.MOODS if m != "snort")
_VERSION = 1
_seq = [0]


def _copy(obj):
    return json.loads(json.dumps(obj))


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x


def _safe_ts(x):
    return isinstance(x, str) and len(x) <= 40 and all(" " <= c <= "~" for c in x)


def _str_list(x):
    return isinstance(x, list) and all(isinstance(i, str) for i in x)


def _valid_config_value(key, val):
    if key == "idle_minutes":
        return _is_num(val) and val > 0 and val != float("inf")
    if key == "mood_decay_prompts":
        return _is_int(val) and val >= 1
    if key in ("commit_aliases", "happy_commands"):
        return _str_list(val)
    if key == "plant_side":
        return val in ("left", "right")
    return isinstance(val, bool)


def _abs_env(name, fallback):
    val = os.environ.get(name)
    if val and os.path.isabs(val):
        return val
    return os.path.join(os.path.expanduser("~"), fallback)


def state_dir():
    return os.path.join(_abs_env("XDG_STATE_HOME", ".local/state"), "prompt-goblin")


def state_path():
    return os.path.join(state_dir(), "state.json")


def cache_path():
    return os.path.join(state_dir(), "config.cache.json")


def ensure_private_dir(path):
    """makedirs; chmod 0700 on every folder we create (leaves existing ones alone)."""
    missing = []
    p = path
    while p and not os.path.isdir(p):
        missing.append(p)
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    for d in reversed(missing):
        try:
            os.mkdir(d, 0o700)
        except FileExistsError:
            continue
        os.chmod(d, 0o700)


def atomic_write_json(path, obj):
    """Write compact JSON to a unique 0600 temp file, then os.replace. Raises on failure."""
    ensure_private_dir(os.path.dirname(path))
    _seq[0] += 1
    tmp = "%s.%d.%d.%s.tmp" % (path, os.getpid(), _seq[0], os.urandom(4).hex())
    data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n"
    fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            obj = json.load(f)
    except Exception:
        return None
    return obj if isinstance(obj, dict) else None


def load_state():
    st = _copy(DEFAULT_STATE)
    raw = _read_json(state_path())
    if raw is None:
        return st
    v = raw.get("v")
    if not _is_int(v) or v > _VERSION:
        return st
    if raw.get("mood") in _MOODS:
        st["mood"] = raw["mood"]
    if _is_int(raw.get("mood_age")) and raw["mood_age"] >= 0:
        st["mood_age"] = raw["mood_age"]
    if _is_num(raw.get("last_prompt_ts")):
        st["last_prompt_ts"] = float(raw["last_prompt_ts"])
    c = raw.get("counters")
    if isinstance(c, dict):
        for k in st["counters"]:
            if _is_int(c.get(k)) and c[k] >= 0:
                st["counters"][k] = c[k]
    if isinstance(raw.get("last_segment"), str):
        st["last_segment"] = raw["last_segment"]
    cur = raw.get("garden_cursor")
    if (isinstance(cur, list) and len(cur) == 2 and all(_is_int(i) and i >= 0 for i in cur)):
        st["garden_cursor"] = list(cur)
    g = raw.get("glance")
    if (isinstance(g, dict) and g.get("change") in ("grow", "wilt", "replant") and _safe_ts(g.get("ts"))
            and all(g.get(k) is None or _is_num(g.get(k)) for k in ("x", "y"))):
        st["glance"] = {"change": g["change"], "x": g.get("x"), "y": g.get("y"), "ts": g["ts"]}
    if _is_num(raw.get("garden_seen_ts")):
        st["garden_seen_ts"] = float(raw["garden_seen_ts"])
    return st


def save_state(st):
    try:
        out = dict(st)
        out["v"] = _VERSION
        atomic_write_json(state_path(), out)
        return True
    except Exception:
        return False


def read_config_cache():
    cfg = _copy(DEFAULT_CONFIG)
    raw = _read_json(cache_path())
    if raw is None:
        return cfg
    v = raw.get("v")
    if not _is_int(v) or v > _VERSION:
        return cfg
    for key in DEFAULT_CONFIG:
        if key in raw and _valid_config_value(key, raw[key]):
            cfg[key] = _copy(raw[key])
    return cfg


def write_config_cache(cfg):
    """Write cfg (plus v). Extra keys such as "source" are kept as given."""
    try:
        out = dict(cfg)
        out["v"] = _VERSION
        atomic_write_json(cache_path(), out)
    except Exception:
        pass
