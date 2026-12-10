"""config.toml reader and config.cache.json compiler. Never imported by `goblin prompt`."""
from __future__ import annotations

import math
import os
import re

from . import state

_MAX_IDLE_MINUTES = 1440
_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(\d+\.\d+([eE][+-]?\d+)?|\d+[eE][+-]?\d+)$")
_ESC = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}


def config_path():
    base = os.environ.get("XDG_CONFIG_HOME", "")
    if not base or not os.path.isabs(base):
        base = os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "prompt-goblin", "config.toml")


def _parse_string(s, i):
    """s[i] is the opening quote. Returns (value, index after closing quote)."""
    out = []
    i += 1
    while i < len(s):
        c = s[i]
        if c == '"':
            return "".join(out), i + 1
        if c == "\\":
            i += 1
            if i >= len(s) or s[i] not in _ESC:
                raise ValueError("bad escape")
            out.append(_ESC[s[i]])
        else:
            out.append(c)
        i += 1
    raise ValueError("unterminated string")


def _skip_ws(s, i):
    while i < len(s) and s[i] in " \t":
        i += 1
    return i


def _parse_value(s, i):
    """Returns (value, index after value)."""
    i = _skip_ws(s, i)
    if i >= len(s):
        raise ValueError("missing value")
    if s[i] == '"':
        return _parse_string(s, i)
    if s[i] == "[":
        items = []
        i = _skip_ws(s, i + 1)
        while True:
            if i >= len(s):
                raise ValueError("unterminated array")
            if s[i] == "]":
                return items, i + 1
            if s[i] != '"':
                raise ValueError("array items must be strings")
            val, i = _parse_string(s, i)
            items.append(val)
            i = _skip_ws(s, i)
            if i < len(s) and s[i] == ",":
                i = _skip_ws(s, i + 1)
            elif i < len(s) and s[i] == "]":
                continue
            else:
                raise ValueError("bad array")
    j = i
    while j < len(s) and s[j] not in " \t#":
        j += 1
    tok = s[i:j]
    if tok == "true":
        return True, j
    if tok == "false":
        return False, j
    if _INT_RE.match(tok):
        return int(tok), j
    if _FLOAT_RE.match(tok):
        return float(tok), j
    raise ValueError("bad value %r" % tok)


def parse_flat_toml(text):
    """Tiny parser for flat `key = value` files. Raises ValueError on any bad line."""
    result = {}
    for line in text.splitlines():
        line = line.strip().lstrip("﻿")
        if not line or line.startswith("#"):
            continue
        key, eq, rest = line.partition("=")
        key = key.strip()
        if not eq or not re.match(r"^[A-Za-z0-9_-]+$", key):
            raise ValueError("bad line")
        val, i = _parse_value(rest, 0)
        tail = rest[i:].strip()
        if tail and not tail.startswith("#"):
            raise ValueError("trailing text")
        result[key] = val
    return result


def _valid(key, val):
    """Never raises: any surprise (a huge int, odd type) means invalid -> default."""
    try:
        if not state._valid_config_value(key, val):
            return False
        if key == "idle_minutes":
            # Range first: comparing a huge int with a number is safe, isfinite(huge int) is not.
            return 0 < val <= _MAX_IDLE_MINUTES and math.isfinite(val)
        return True
    except Exception:
        return False


def validate(raw):
    """DEFAULT_CONFIG overlaid with the valid keys of raw; unknown keys dropped."""
    cfg = state._copy(state.DEFAULT_CONFIG)
    if isinstance(raw, dict):
        for key in state.DEFAULT_CONFIG:
            if key in raw and _valid(key, raw[key]):
                cfg[key] = state._copy(raw[key])
    return cfg


def _load_toml(text):
    try:
        import tomllib
    except ImportError:
        return parse_flat_toml(text)
    return tomllib.loads(text)


def load_config(path=None):
    """Parsed and validated config; a missing, unreadable or bad file gives defaults."""
    try:
        with open(path or config_path(), "r", encoding="utf-8") as f:
            text = f.read()
        return validate(_load_toml(text))
    except Exception:
        return validate({})


def _stamp(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return {"mtime_ns": st.st_mtime_ns, "size": st.st_size}


def _cache_current(raw, stamp):
    if not isinstance(raw, dict) or raw.get("v") != 1 or raw.get("source") != stamp:
        return False
    return all(k in raw and _valid(k, raw[k]) for k in state.DEFAULT_CONFIG)


def refresh_cache(force=False):
    """Recompile config.cache.json when config.toml changed (or cache is missing/corrupt)."""
    path = config_path()
    stamp = _stamp(path)
    raw = state._read_json(state.cache_path())
    if not force and _cache_current(raw, stamp):
        return state.read_config_cache()
    cfg = load_config(path)
    out = dict(cfg)
    out["source"] = stamp
    state.write_config_cache(out)
    return cfg
