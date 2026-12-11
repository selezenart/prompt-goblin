"""T22e: window locator. Stub binaries on PATH only; the real osascript / X are never run."""
from __future__ import annotations

import json
import os
import stat
import sys
import time

import pytest

from prompt_goblin import winpos

TTY = "/dev/ttys003"

OSA_OK = "120, 80, 1020, 680"
XWININFO = """
xwininfo: Window id: 0x4a00007 "term"

  Absolute upper-left X:  120
  Absolute upper-left Y:  80
  Relative upper-left X:  0
  Relative upper-left Y:  0
  Width: 900
  Height: 600
  Depth: 24
"""
XDOTOOL_SHELL = "WINDOW=79691783\nX=120\nY=80\nWIDTH=900\nHEIGHT=600\nSCREEN=0\n"


@pytest.fixture
def stubs(tmp_path, monkeypatch):
    """Empty PATH dir; make(name, stdout, rc=0, stderr='') drops a stub that logs its argv."""
    d = tmp_path / "bin"
    d.mkdir()
    log = tmp_path / "calls.log"
    monkeypatch.setenv("PATH", str(d))
    for k in ("SSH_CONNECTION", "SSH_TTY", "TMUX", "STY", "WSL_DISTRO_NAME", "WAYLAND_DISPLAY",
              "XDG_SESSION_TYPE", "DISPLAY", "WINDOWID", "TERM_PROGRAM"):
        monkeypatch.delenv(k, raising=False)

    class S:
        path = d

        def make(self, name, stdout="", rc=0, stderr="", sleep=0):
            p = d / name
            if sleep and not (d / "sleep").exists():
                (d / "sleep").symlink_to("/bin/sleep")
            p.write_text("#!/bin/sh\n{ printf '%s'; for a; do case \"$a\" in *\"\n\"*) a=SCRIPT;; esac; printf ' %%s' \"$a\"; done; echo; } >> '%s'\n%s%s%sexit %d\n" % (
                name, log, ("sleep %s\n" % sleep) if sleep else "",
                ("printf '%%s\\n' '%s'\n" % stdout) if stdout else "",
                ("printf '%%s\\n' '%s' >&2\n" % stderr) if stderr else "", rc))
            p.chmod(p.stat().st_mode | stat.S_IXUSR)

        def calls(self):
            return log.read_text().splitlines() if log.exists() else []
    return S()


def linux(monkeypatch, display=":0"):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("DISPLAY", display)


def mac(monkeypatch, prog="Apple_Terminal"):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("TERM_PROGRAM", prog)


def cache_file(tmp_path):
    return tmp_path / "state" / "prompt-goblin" / "win" / "ttys003.json"


# ---------- pure parsers ----------

def test_parse_osascript_bounds():
    assert winpos.parse_osascript_bounds(OSA_OK) == {"x": 120, "y": 80, "w": 900, "h": 600}
    assert winpos.parse_osascript_bounds("120,80,1020,680\n") == {"x": 120, "y": 80, "w": 900, "h": 600}
    assert winpos.parse_osascript_bounds("-1500, 20, -600, 700") == {"x": -1500, "y": 20, "w": 900, "h": 680}
    for bad in ("", "nope", "1, 2, 3", "1, 2, 3, x", "10, 10, 5, 5"):
        assert winpos.parse_osascript_bounds(bad) is None


def test_parse_xwininfo():
    assert winpos.parse_xwininfo(XWININFO) == {"x": 120, "y": 80, "w": 900, "h": 600}
    assert winpos.parse_xwininfo("garbage") is None
    assert winpos.parse_xwininfo(XWININFO.replace("Width: 900", "")) is None


def test_parse_xdotool_shell():
    assert winpos.parse_xdotool_shell(XDOTOOL_SHELL) == {"x": 120, "y": 80, "w": 900, "h": 600}
    assert winpos.parse_xdotool_shell("X=1\nY=2\n") is None
    assert winpos.parse_xdotool_shell("X=a\nY=2\nWIDTH=3\nHEIGHT=4") is None


def test_ttykey():
    assert winpos.ttykey("/dev/ttys003") == "ttys003"
    assert winpos.ttykey("/dev/pts/4") == "pts-4"
    for bad in ("", None, "ttys003", "/dev/../etc/x", "/dev/a b", "/dev/;rm", 5):
        assert winpos.ttykey(bad) is None


# ---------- skip conditions: no subprocess ----------

@pytest.mark.parametrize("env,reason", [
    ({"SSH_CONNECTION": "1 2 3 4"}, "ssh"),
    ({"SSH_TTY": "/dev/pts/1"}, "ssh"),
    ({"TMUX": "/tmp/t,1,0"}, "tmux"),
    ({"STY": "123.pts"}, "tmux"),
    ({"WSL_DISTRO_NAME": "Ubuntu"}, "wsl"),
    ({"WAYLAND_DISPLAY": "wayland-0"}, "wayland"),
    ({"XDG_SESSION_TYPE": "wayland"}, "wayland"),
])
def test_skip_conditions(stubs, monkeypatch, env, reason):
    linux(monkeypatch)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    stubs.make("xdotool", XDOTOOL_SHELL)
    stubs.make("osascript", OSA_OK)
    r = winpos.locate(TTY, foreground=True)
    assert r == {"method": None, "reason": reason}
    assert stubs.calls() == []


def test_no_display_on_linux(stubs, monkeypatch):
    linux(monkeypatch)
    monkeypatch.delenv("DISPLAY")
    assert winpos.locate(TTY)["reason"] == "no-display"


def test_unknown_terminal_on_mac(stubs, monkeypatch):
    mac(monkeypatch, "vscode")
    stubs.make("osascript", OSA_OK)
    assert winpos.locate(TTY)["reason"] == "terminal"
    assert stubs.calls() == []


# ---------- X11 ----------

def test_x11_windowid_with_xdotool(stubs, monkeypatch):
    linux(monkeypatch)
    monkeypatch.setenv("WINDOWID", "79691783")
    stubs.make("xdotool", XDOTOOL_SHELL)
    r = winpos.locate(TTY)
    assert r == {"x": 120, "y": 80, "w": 900, "h": 600, "method": "xdotool"}
    assert stubs.calls() == ["xdotool getwindowgeometry --shell 79691783"]


def test_x11_active_window_xdotool(stubs, monkeypatch):
    linux(monkeypatch)
    stubs.make("xdotool", "79691783")  # same stub answers both calls; second parse falls through
    r = winpos.locate(TTY)
    assert r["method"] is None or r["method"] == "xdotool"
    assert stubs.calls()[0] == "xdotool getactivewindow"


def test_x11_xprop_xwininfo_fallback(stubs, monkeypatch):
    linux(monkeypatch)
    stubs.make("xprop", "_NET_ACTIVE_WINDOW(WINDOW): window id # 0x4a00007")
    stubs.make("xwininfo", XWININFO)
    r = winpos.locate(TTY)
    assert r == {"x": 120, "y": 80, "w": 900, "h": 600, "method": "xwininfo"}
    assert stubs.calls() == ["xprop -root _NET_ACTIVE_WINDOW", "xwininfo -id 0x4a00007"]


def test_x11_xdotool_geometry_fails_uses_xwininfo(stubs, monkeypatch):
    linux(monkeypatch)
    monkeypatch.setenv("WINDOWID", "123")
    stubs.make("xdotool", "", rc=1)
    stubs.make("xwininfo", XWININFO)
    assert winpos.locate(TTY)["method"] == "xwininfo"


def test_x11_no_tools(stubs, monkeypatch):
    linux(monkeypatch)
    assert winpos.locate(TTY) == {"method": None, "reason": "no-tool"}


def test_x11_garbage_is_error(stubs, monkeypatch):
    linux(monkeypatch)
    monkeypatch.setenv("WINDOWID", "123")
    stubs.make("xwininfo", "what")
    assert winpos.locate(TTY) == {"method": None, "reason": "error"}


def test_x11_hang_times_out(stubs, monkeypatch):
    linux(monkeypatch)
    monkeypatch.setenv("WINDOWID", "123")
    monkeypatch.setattr(winpos, "TIMEOUT", 0.3)
    stubs.make("xdotool", XDOTOOL_SHELL, sleep=5)
    t = time.time()
    r = winpos.locate(TTY)
    assert time.time() - t < 3
    assert r["method"] is None


# ---------- macOS ----------

def test_osascript_terminal_foreground(stubs, monkeypatch, tmp_path):
    mac(monkeypatch)
    stubs.make("osascript", OSA_OK)
    r = winpos.locate(TTY, foreground=True)
    assert r == {"x": 120, "y": 80, "w": 900, "h": 600, "method": "osascript-terminal"}
    call = stubs.calls()[0]
    assert call.endswith(TTY)              # tty only as argv
    assert "Terminal" not in TTY


def test_osascript_script_never_embeds_tty(stubs, monkeypatch):
    for prog in ("Apple_Terminal", "iTerm.app"):
        mac(monkeypatch, prog)
        script = winpos.osascript_script(prog)
        assert "ttys003" not in script and "on run argv" in script
    assert "iTerm" in winpos.osascript_script("iTerm.app")


def test_osascript_iterm_method(stubs, monkeypatch):
    mac(monkeypatch, "iTerm.app")
    stubs.make("osascript", OSA_OK)
    assert winpos.locate(TTY, foreground=True)["method"] == "osascript-iterm"


def test_background_never_runs_osascript_without_consent(stubs, monkeypatch):
    mac(monkeypatch)
    stubs.make("osascript", OSA_OK)
    r = winpos.locate(TTY, foreground=False)
    assert r == {"method": None, "reason": "denied"}
    assert stubs.calls() == []


def test_background_runs_osascript_with_consent_flag(stubs, monkeypatch, tmp_path):
    mac(monkeypatch)
    stubs.make("osascript", OSA_OK)
    winpos.locate(TTY, foreground=True)
    assert json.loads(cache_file(tmp_path).read_text())["consent"] == "ok"
    n = len(stubs.calls())
    r = winpos.locate(TTY, foreground=False)
    assert r["method"] == "osascript-terminal" and len(stubs.calls()) == n + 1


def test_error_1743_is_denied(stubs, monkeypatch, tmp_path):
    mac(monkeypatch)
    stubs.make("osascript", "", rc=1,
               stderr="execution error: Not authorized to send Apple events to Terminal. (-1743)")
    r = winpos.locate(TTY, foreground=True)
    assert r == {"method": None, "reason": "denied"}
    assert "consent" not in json.loads(cache_file(tmp_path).read_text()) or \
        json.loads(cache_file(tmp_path).read_text())["consent"] != "ok"


def test_osascript_no_match_is_error(stubs, monkeypatch):
    mac(monkeypatch)
    stubs.make("osascript", "", rc=0)
    assert winpos.locate(TTY, foreground=True)["reason"] == "error"


def test_osascript_missing_is_no_tool(stubs, monkeypatch):
    mac(monkeypatch)
    assert winpos.locate(TTY, foreground=True)["reason"] == "no-tool"


# ---------- cache ----------

def test_cache_written_private(stubs, monkeypatch, tmp_path):
    linux(monkeypatch)
    monkeypatch.setenv("WINDOWID", "1")
    stubs.make("xdotool", XDOTOOL_SHELL)
    winpos.locate(TTY, foreground=True)
    f = cache_file(tmp_path)
    assert stat.S_IMODE(f.stat().st_mode) == 0o600
    assert stat.S_IMODE(f.parent.stat().st_mode) == 0o700
    d = json.loads(f.read_text())
    assert d["v"] == 1 and d["x"] == 120 and d["method"] == "xdotool" and isinstance(d["ts"], (int, float))
    assert not [p for p in f.parent.iterdir() if p.name.endswith(".tmp")]
    assert winpos.read_cache(TTY)["w"] == 900


def test_read_cache_bad_inputs(tmp_path):
    assert winpos.read_cache(TTY) is None
    assert winpos.read_cache("../x") is None
    f = cache_file(tmp_path)
    f.parent.mkdir(parents=True)
    f.write_text("{not json")
    assert winpos.read_cache(TTY) is None


# ---------- refresh_if_due ----------

def _seen(days_ago=0.0):
    return {"garden_seen_ts": time.time() - days_ago * 86400}


def _setup_x11(stubs, monkeypatch):
    linux(monkeypatch)
    monkeypatch.setenv("WINDOWID", "1")
    stubs.make("xdotool", XDOTOOL_SHELL)


def test_refresh_runs_and_caches(stubs, monkeypatch, tmp_path):
    _setup_x11(stubs, monkeypatch)
    winpos.refresh_if_due(TTY, {"garden_glance": True}, _seen(1))
    assert cache_file(tmp_path).exists() and len(stubs.calls()) == 1


def test_refresh_iso_timestamp(stubs, monkeypatch, tmp_path):
    _setup_x11(stubs, monkeypatch)
    ts = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - 3600))
    winpos.refresh_if_due(TTY, {"garden_glance": True}, {"garden_seen_ts": ts})
    assert len(stubs.calls()) == 1


@pytest.mark.parametrize("cfg,st,tty", [
    ({"garden_glance": False}, _seen(), TTY),
    ({"garden_glance": True}, _seen(), None),
    ({"garden_glance": True}, _seen(), ""),
    ({"garden_glance": True}, {}, TTY),
    ({"garden_glance": True}, {"garden_seen_ts": None}, TTY),
    ({"garden_glance": True}, {"garden_seen_ts": "junk"}, TTY),
    ({"garden_glance": True}, _seen(8), TTY),
])
def test_refresh_skipped(stubs, monkeypatch, tmp_path, cfg, st, tty):
    _setup_x11(stubs, monkeypatch)
    winpos.refresh_if_due(tty, cfg, st)
    assert stubs.calls() == [] and not cache_file(tmp_path).exists()


def test_refresh_respects_ttl(stubs, monkeypatch, tmp_path):
    _setup_x11(stubs, monkeypatch)
    cfg = {"garden_glance": True}
    winpos.refresh_if_due(TTY, cfg, _seen())
    winpos.refresh_if_due(TTY, cfg, _seen())
    assert len(stubs.calls()) == 1
    f = cache_file(tmp_path)
    d = json.loads(f.read_text())
    d["ts"] -= 61
    f.write_text(json.dumps(d))
    winpos.refresh_if_due(TTY, cfg, _seen())
    assert len(stubs.calls()) == 2


def test_refresh_denied_ttl_is_24h(stubs, monkeypatch, tmp_path):
    mac(monkeypatch)
    stubs.make("osascript", OSA_OK)
    cfg = {"garden_glance": True}
    winpos.refresh_if_due(TTY, cfg, _seen())       # no consent: denied cached, no osascript
    assert stubs.calls() == []
    f = cache_file(tmp_path)
    d = json.loads(f.read_text())
    assert d["reason"] == "denied"
    d["ts"] -= 3600
    f.write_text(json.dumps(d))
    winpos.refresh_if_due(TTY, cfg, _seen())
    assert json.loads(f.read_text())["ts"] == d["ts"]   # untouched, still inside 24 h
    d["ts"] -= 24 * 3600
    f.write_text(json.dumps(d))
    winpos.refresh_if_due(TTY, cfg, _seen())
    assert json.loads(f.read_text())["ts"] > d["ts"]


def test_refresh_keeps_consent(stubs, monkeypatch, tmp_path):
    mac(monkeypatch)
    stubs.make("osascript", OSA_OK)
    winpos.locate(TTY, foreground=True)
    f = cache_file(tmp_path)
    d = json.loads(f.read_text())
    d["ts"] -= 120
    f.write_text(json.dumps(d))
    winpos.refresh_if_due(TTY, {"garden_glance": True}, _seen())
    nd = json.loads(f.read_text())
    assert nd["consent"] == "ok" and nd["method"] == "osascript-terminal"


def test_refresh_never_raises(stubs, monkeypatch):
    _setup_x11(stubs, monkeypatch)
    monkeypatch.setattr(winpos, "locate", lambda *a, **k: 1 / 0)
    winpos.refresh_if_due(TTY, {"garden_glance": True}, _seen())


def test_hot_path_modules_do_not_import_winpos():
    import subprocess
    code = "import sys; import prompt_goblin.state; print('prompt_goblin.winpos' in sys.modules)"
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True,
                         env={**os.environ, "PYTHONPATH": os.path.join(os.path.dirname(__file__), "..", "src")})
    assert out.stdout.strip() == "False"
