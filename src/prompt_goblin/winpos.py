"""Where is this terminal window on screen? Used by `goblin record` (background) and `goblin doctor`.

Never imported on the hot path (`goblin prompt`): it needs subprocess. Stdlib only; every
subprocess has an argv list, stdin=DEVNULL and a short shared deadline. See design-v1.1 A.2.
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import time

from . import state

TIMEOUT = 2.0           # total seconds for one locate() (background and non-mac)
FOREGROUND_MAC_TIMEOUT = 60.0   # `goblin doctor` on macOS: the first osascript may wait on the Automation dialog
TTL = 60                # cache lifetime, seconds
DENIED_TTL = 24 * 3600
SEEN_WINDOW = 7 * 24 * 3600

_TTY_RE = re.compile(r"^/dev/[A-Za-z0-9_./-]+$")

_OSA_TERMINAL = """on run argv
  set t to item 1 of argv
  tell application "Terminal"
    repeat with w in windows
      repeat with tb in tabs of w
        if (tty of tb) is t then
          set b to bounds of w
          return ((item 1 of b) as text) & "," & ((item 2 of b) as text) & "," & ((item 3 of b) as text) & "," & ((item 4 of b) as text)
        end if
      end repeat
    end repeat
  end tell
  return ""
end run
"""

_OSA_ITERM = """on run argv
  set t to item 1 of argv
  tell application "iTerm2"
    repeat with w in windows
      repeat with tb in tabs of w
        repeat with s in sessions of tb
          if (tty of s) is t then
            set b to bounds of w
            return ((item 1 of b) as text) & "," & ((item 2 of b) as text) & "," & ((item 3 of b) as text) & "," & ((item 4 of b) as text)
          end if
        end repeat
      end repeat
    end repeat
  end tell
  return ""
end run
"""


# ---------- pure parsers ----------

def _box(x, y, w, h):
    return {"x": x, "y": y, "w": w, "h": h}


def parse_osascript_bounds(text):
    """'x1, y1, x2, y2' (AppleScript bounds) -> {x,y,w,h} or None."""
    try:
        nums = [int(p) for p in re.split(r"[,\s]+", (text or "").strip()) if p != ""]
    except ValueError:
        return None
    if len(nums) != 4 or nums[2] <= nums[0] or nums[3] <= nums[1]:
        return None
    return _box(nums[0], nums[1], nums[2] - nums[0], nums[3] - nums[1])


def parse_xwininfo(text):
    vals = {}
    for key, pat in (("x", r"Absolute upper-left X:\s*(-?\d+)"), ("y", r"Absolute upper-left Y:\s*(-?\d+)"),
                     ("w", r"^\s*Width:\s*(\d+)"), ("h", r"^\s*Height:\s*(\d+)")):
        m = re.search(pat, text or "", re.M)
        if not m:
            return None
        vals[key] = int(m.group(1))
    return _box(vals["x"], vals["y"], vals["w"], vals["h"])


def parse_xdotool_shell(text):
    kv = {}
    for line in (text or "").splitlines():
        k, sep, v = line.partition("=")
        if sep:
            kv[k.strip()] = v.strip()
    try:
        return _box(int(kv["X"]), int(kv["Y"]), int(kv["WIDTH"]), int(kv["HEIGHT"]))
    except (KeyError, ValueError):
        return None


def osascript_script(term_program):
    return _OSA_ITERM if term_program == "iTerm.app" else _OSA_TERMINAL


def ttykey(tty):
    """'/dev/ttys003' -> 'ttys003'; '/dev/pts/4' -> 'pts-4'; None when not a plain /dev path."""
    if not isinstance(tty, str) or not _TTY_RE.match(tty) or ".." in tty:
        return None
    key = tty[len("/dev/"):].strip("/").replace("/", "-")
    return key or None


# ---------- subprocess ----------

class _Run:
    """Runs argv lists under one shared deadline. result(): (rc, out, err), or 'missing' / 'timeout'."""

    def __init__(self, total):
        self.end = time.monotonic() + total
        self.found = False

    def __call__(self, argv):
        left = self.end - time.monotonic()
        if left <= 0:
            return "timeout"
        try:
            p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
                                 start_new_session=True)
        except (FileNotFoundError, PermissionError):
            return "missing"
        except OSError:
            return "timeout"
        self.found = True
        try:
            out, err = p.communicate(timeout=left)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                p.kill()
            try:
                p.communicate(timeout=0.5)
            except Exception:
                pass
            return "timeout"
        return p.returncode, out, err


def _ok(res):
    return isinstance(res, tuple) and res[0] == 0


# ---------- cache ----------

def _cache_file(tty):
    key = ttykey(tty)
    return os.path.join(state.state_dir(), "win", "tty-" + key + ".json") if key else None


def read_cache(tty):
    path = _cache_file(tty)
    if not path:
        return None
    d = state._read_json(path)
    if not d or d.get("v") != 1 or not isinstance(d.get("ts"), (int, float)):
        return None
    return d


def _write_cache(tty, result, now):
    path = _cache_file(tty)
    if not path:
        return
    d = {"v": 1, "ts": now, "method": result.get("method")}
    for k in ("x", "y", "w", "h", "reason"):
        if k in result:
            d[k] = result[k]
    try:
        state.atomic_write_json(path, d)
    except Exception:
        pass


def _consent_file():
    return os.path.join(state.state_dir(), "win", "consent.json")


def _read_consent():
    d = state._read_json(_consent_file())
    return d if isinstance(d, dict) else {}


def _has_consent(prog):
    return _read_consent().get(prog) == "ok"


def _set_consent(prog, ok):
    """Consent is per terminal app (TERM_PROGRAM), not per tty: tty names are reused across apps."""
    try:
        d = _read_consent()
        if ok:
            if d.get(prog) == "ok":
                return
            d[prog] = "ok"
        else:
            if prog not in d:
                return
            d.pop(prog)
        state.atomic_write_json(_consent_file(), d)
    except Exception:
        pass


def _fresh(d, now):
    ttl = DENIED_TTL if d.get("reason") == "denied" else TTL
    age = now - d["ts"]
    return -5 <= age < ttl


# ---------- locating ----------

def _skip_reason(env, platform):
    if env.get("SSH_CONNECTION") or env.get("SSH_TTY"):
        return "ssh"
    if env.get("TMUX") or env.get("STY"):
        return "tmux"
    if env.get("WSL_DISTRO_NAME"):
        return "wsl"
    if platform.startswith("linux"):
        if env.get("WAYLAND_DISPLAY") or env.get("XDG_SESSION_TYPE") == "wayland":
            return "wayland"
        if not env.get("DISPLAY"):
            return "no-display"
    return None


def _locate_mac(tty, env, foreground, run):
    prog = env.get("TERM_PROGRAM")
    if prog not in ("Apple_Terminal", "iTerm.app"):
        return {"method": None, "reason": "terminal"}
    if not foreground and not _has_consent(prog):
        return {"method": None, "reason": "no-consent"}
    res = run(["osascript", "-e", osascript_script(prog), tty])
    if res == "missing":
        return {"method": None, "reason": "no-tool"}
    if res == "timeout":
        return {"method": None, "reason": "error"}
    rc, out, err = res
    if rc != 0:
        if "-1743" in (err or ""):
            _set_consent(prog, False)
            return {"method": None, "reason": "denied"}
        return {"method": None, "reason": "error"}
    box = parse_osascript_bounds(out)
    if not box:
        return {"method": None, "reason": "error"}
    if foreground:
        _set_consent(prog, True)
    box["method"] = "osascript-iterm" if prog == "iTerm.app" else "osascript-terminal"
    return box


def _locate_x11(env, run):
    wid = (env.get("WINDOWID") or "").strip()
    if not re.match(r"^(0x[0-9a-fA-F]+|\d+)$", wid):
        wid = ""
    if not wid:
        res = run(["xdotool", "getactivewindow"])
        if _ok(res) and re.match(r"^\d+$", res[1].strip()):
            wid = res[1].strip()
        else:
            res = run(["xprop", "-root", "_NET_ACTIVE_WINDOW"])
            m = re.search(r"0x[0-9a-fA-F]+", res[1]) if _ok(res) else None
            if m and int(m.group(0), 16) != 0:
                wid = m.group(0)
    if not wid:
        return {"method": None, "reason": "error" if run.found else "no-tool"}
    res = run(["xdotool", "getwindowgeometry", "--shell", wid])
    box = parse_xdotool_shell(res[1]) if _ok(res) else None
    if box:
        box["method"] = "xdotool"
        return box
    res = run(["xwininfo", "-id", wid])
    box = parse_xwininfo(res[1]) if _ok(res) else None
    if box:
        box["method"] = "xwininfo"
        return box
    return {"method": None, "reason": "error" if run.found else "no-tool"}


def locate(tty, foreground=True):
    """-> {"x","y","w","h","method"} or {"method": None, "reason": ...}. Writes the cache; never raises.

    Reasons: ssh tmux wsl wayland no-display terminal no-tool error, "denied" (a real macOS
    -1743, cached 24 h) and "no-consent" (background asked before `goblin doctor` was allowed
    for this terminal app; normal 60 s TTL, retried once consent exists).
    Background (foreground=False) never runs osascript unless a foreground run succeeded for the
    same TERM_PROGRAM (win/consent.json; tty caches are win/tty-<key>.json, so they cannot collide), so no Automation dialog can pop up from a prompt hook.
    Foreground osascript gets FOREGROUND_MAC_TIMEOUT so the user can answer that dialog.
    """
    try:
        if not ttykey(tty):
            return {"method": None, "reason": "error"}
        env = os.environ
        now = time.time()
        reason = _skip_reason(env, sys.platform)
        if reason:
            result = {"method": None, "reason": reason}
        elif sys.platform == "darwin":
            result = _locate_mac(tty, env, foreground, _Run(FOREGROUND_MAC_TIMEOUT if foreground else TIMEOUT))
        elif sys.platform.startswith("linux"):
            result = _locate_x11(env, _Run(TIMEOUT))
        else:
            result = {"method": None, "reason": "terminal"}
        _write_cache(tty, result, now)
        return result
    except Exception:
        return {"method": None, "reason": "error"}


def _to_epoch(v):
    """garden_seen_ts is a float epoch (state.load_state, set by cmd_prompt); anything else -> None."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    v = float(v)
    return v if v == v and v > 0 else None


def refresh_if_due(tty, cfg, st):
    """For `goblin record`: refresh the tty's cached window when a garden event was seen lately."""
    try:
        if not cfg.get("garden_glance", True) or not ttykey(tty):
            return
        seen = _to_epoch(st.get("garden_seen_ts"))
        now = time.time()
        if seen is None or now - seen > SEEN_WINDOW:
            return
        cached = read_cache(tty)
        if cached and _fresh(cached, now):
            return
        locate(tty, foreground=False)
    except Exception:
        return
