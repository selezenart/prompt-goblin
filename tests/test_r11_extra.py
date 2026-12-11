"""Round 11 extra probes: glance reader, side_for, winpos stubs, old state, plant_side."""
from __future__ import annotations

import json
import os
import time

import pytest

from prompt_goblin import config, glance, state, winpos

TTY = "/dev/ttys003"


def _ev(change="grow", x=10, y=20, **kw):
    d = {"v": 1, "ts": "2026-12-10T10:00:00Z", "source": "commit-garden", "event": "garden",
         "data": {"change": change, "x": x, "y": y}}
    d.update(kw)
    return json.dumps(d)


def _log(tmp_path, text=b""):
    p = tmp_path / "ev.jsonl"
    p.write_bytes(text if isinstance(text, bytes) else text.encode())
    return str(p)


def _cursor_at_end(p):
    s = os.stat(p)
    return [s.st_ino, s.st_size]


# ---------- glance reader ----------

def test_garbled_lines_skipped(tmp_path):
    p = _log(tmp_path)
    cur = _cursor_at_end(p)
    with open(p, "ab") as f:
        f.write(b"\xff\xfe not json\n{bad\n" + b'{"event":"garden"\n' + b"[1,2]\n" + _ev("grow").encode() + b"\n"
                + b'"garden"\n' + b"\x00\x00\n")
    ev, new = glance.read_garden(p, cur)
    assert ev["change"] == "grow"
    assert new[1] == os.stat(p).st_size


def test_all_garbage_returns_none_cursor_advances(tmp_path):
    p = _log(tmp_path)
    cur = _cursor_at_end(p)
    with open(p, "ab") as f:
        f.write(b"\xff\xfe\n" * 50)
    ev, new = glance.read_garden(p, cur)
    assert ev is None and new[1] == os.stat(p).st_size


def test_huge_append_reads_bounded_and_keeps_newest(tmp_path):
    p = _log(tmp_path)
    cur = _cursor_at_end(p)
    with open(p, "ab") as f:
        f.write(_ev("wilt").encode() + b"\n")
        f.write((b"x" * 99 + b"\n") * 20000)  # ~2 MB of noise
        f.write(_ev("replant").encode() + b"\n")
    ev, new = glance.read_garden(p, cur)
    assert ev is not None and ev["change"] == "replant"
    assert new[1] == os.stat(p).st_size


def test_huge_single_line_no_newline(tmp_path):
    p = _log(tmp_path)
    cur = _cursor_at_end(p)
    with open(p, "ab") as f:
        f.write(b"y" * 1_000_000)
    ev, new = glance.read_garden(p, cur)
    assert ev is None
    ev2, new2 = glance.read_garden(p, new)
    assert ev2 is None


def test_partial_last_line_then_completed(tmp_path):
    p = _log(tmp_path)
    cur = _cursor_at_end(p)
    line = _ev("wilt").encode()
    with open(p, "ab") as f:
        f.write(line[:30])
    ev, cur = glance.read_garden(p, cur)
    assert ev is None
    with open(p, "ab") as f:
        f.write(line[30:] + b"\n")
    ev, cur = glance.read_garden(p, cur)
    assert ev and ev["change"] == "wilt"


def test_trim_new_inode_between_reads(tmp_path):
    p = _log(tmp_path, _ev("grow") + "\n")
    cur = _cursor_at_end(p)
    new = str(tmp_path / "new.jsonl")
    with open(new, "wb") as f:
        f.write(((_ev("wilt") + "\n") * 5).encode())
    os.replace(new, p)
    assert os.stat(p).st_ino != cur[0]
    ev, c2 = glance.read_garden(p, cur)
    assert ev is None                      # nothing replayed
    assert c2 == _cursor_at_end(p)
    with open(p, "ab") as f:
        f.write((_ev("replant") + "\n").encode())
    ev, c3 = glance.read_garden(p, c2)
    assert ev["change"] == "replant"


def test_trim_same_inode_shrunk(tmp_path):
    p = _log(tmp_path, (_ev("grow") + "\n") * 10)
    cur = _cursor_at_end(p)
    with open(p, "r+b") as f:
        f.truncate(10)
    ev, c2 = glance.read_garden(p, cur)
    assert ev is None and c2[1] == 10


def test_missing_file_and_bad_cursors(tmp_path):
    assert glance.read_garden(str(tmp_path / "nope"), [1, 2]) == (None, None)
    p = _log(tmp_path, _ev("grow") + "\n")
    for bad in ("x", [1], [1, 2, 3], ["a", "b"], [True, 1], None, {"a": 1}, [-1, -5], [1.5, 2.5]):
        ev, c = glance.read_garden(p, bad)
        assert ev is None
        assert c == _cursor_at_end(p)


@pytest.mark.parametrize("xs,ys", [("null", "null"), ("null", "5"), ("5", "null"), ('"12"', "3"),
                                   ('"a"', '"b"'), ("true", "false"), ("[1]", "{}"),
                                   ("NaN", "1"), ("1e999", "1")])
def test_null_and_bad_coords_still_read(tmp_path, xs, ys):
    p = _log(tmp_path)
    cur = _cursor_at_end(p)
    raw = ('{"v":1,"ts":"t","source":"commit-garden","event":"garden",'
           '"data":{"change":"grow","x":%s,"y":%s}}' % (xs, ys))
    with open(p, "ab") as f:
        f.write(raw.encode() + b"\n")
    ev, _ = glance.read_garden(p, cur)
    assert ev is not None and ev["change"] == "grow"
    for k in ("x", "y"):
        assert ev[k] is None or (isinstance(ev[k], (int, float)) and not isinstance(ev[k], bool)
                                 and ev[k] == ev[k] and abs(ev[k]) != float("inf"))
    if xs in ('"12"', '"a"', "true", "[1]", "NaN", "1e999", "null"):
        assert ev["x"] is None


def test_invalid_change_ignored(tmp_path):
    p = _log(tmp_path)
    cur = _cursor_at_end(p)
    with open(p, "ab") as f:
        for ch in ("planted", "GROW", "", "grow ", "zzz"):
            f.write((_ev(ch) + "\n").encode())
    ev, new = glance.read_garden(p, cur)
    assert ev is None and new[1] == os.stat(p).st_size


def test_unknown_and_nonstring_change_never_raises(tmp_path):
    p = _log(tmp_path)
    cur = _cursor_at_end(p)
    with open(p, "ab") as f:
        f.write((_ev("zzz-unknown") + "\n").encode())
        f.write((_ev(5) + "\n").encode())
        f.write((_ev(None) + "\n").encode())
    ev, _ = glance.read_garden(p, cur)
    assert ev is None


def test_mood_glance_display_unknown_change_safe():
    from prompt_goblin import mood
    for ch in ("zzz", "", None, 5):
        out = mood.glance_display("ok", ch, "left")
        assert out is not None


@pytest.mark.parametrize("win", [None, {}, {"x": "a", "w": 1}, {"x": None, "w": None}, [], "s",
                                 {"x": 0, "w": float("nan")}])
def test_side_for_bad_win_falls_back(win):
    assert glance.side_for(win, 5, 5, "left") == "left"
    assert glance.side_for(win, 5, 5, "right") == "right"
    assert glance.side_for(win, 5, 5, "bogus") == "right"


@pytest.mark.parametrize("gx,gy", [("12", 1), (None, 1), (1, None), ("a", "b"), (True, 1)])
def test_side_for_non_numeric_garden(gx, gy):
    win = {"x": 0, "w": 100}
    assert glance.side_for(win, gx, gy, "left") == "left"


# ---------- winpos with stub binaries ----------

def _stub(dirp, name, body):
    p = dirp / name
    p.write_text("#!/bin/sh\n" + body + "\n")
    p.chmod(0o755)


@pytest.fixture
def stubenv(tmp_path, monkeypatch):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    monkeypatch.setenv("PATH", str(bindir) + ":/bin:/usr/bin")
    for k in ("SSH_CONNECTION", "SSH_TTY", "TMUX", "STY", "WSL_DISTRO_NAME", "WAYLAND_DISPLAY",
              "XDG_SESSION_TYPE", "WINDOWID"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(winpos, "TIMEOUT", 0.6)
    return bindir


def _mac(monkeypatch):
    monkeypatch.setattr(winpos.sys, "platform", "darwin")
    monkeypatch.setenv("TERM_PROGRAM", "Apple_Terminal")


def _x11(monkeypatch):
    monkeypatch.setattr(winpos.sys, "platform", "linux")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("WINDOWID", "79691783")


def test_osascript_hang_honours_timeout(stubenv, monkeypatch):
    _mac(monkeypatch)
    monkeypatch.setattr(winpos, "FOREGROUND_MAC_TIMEOUT", 0.6)
    _stub(stubenv, "osascript", "exec /bin/sleep 30")
    t = time.monotonic()
    r = winpos.locate(TTY, foreground=True)
    assert time.monotonic() - t < 3
    assert r["method"] is None and r["reason"] == "error"


def test_x11_hang_honours_total_deadline(stubenv, monkeypatch):
    _x11(monkeypatch)
    for n in ("xdotool", "xwininfo", "xprop"):
        _stub(stubenv, n, "exec /bin/sleep 30")
    t = time.monotonic()
    r = winpos.locate(TTY, foreground=True)
    assert time.monotonic() - t < 3
    assert r["method"] is None


def test_osascript_garbage_output(stubenv, monkeypatch):
    _mac(monkeypatch)
    _stub(stubenv, "osascript", "printf '\\377\\376 garbage, ,, 1e9999 x'; exit 0")
    r = winpos.locate(TTY, foreground=True)
    assert r["method"] is None and r["reason"] == "error"


def test_osascript_nonzero_not_denied(stubenv, monkeypatch):
    _mac(monkeypatch)
    _stub(stubenv, "osascript", "echo boom >&2; exit 3")
    r = winpos.locate(TTY, foreground=True)
    assert r["method"] is None and r["reason"] == "error"


def test_osascript_denied_1743(stubenv, monkeypatch):
    _mac(monkeypatch)
    _stub(stubenv, "osascript", "echo 'execution error: Not authorized (-1743)' >&2; exit 1")
    r = winpos.locate(TTY, foreground=True)
    assert r["reason"] == "denied"


def test_x11_garbage_and_nonzero(stubenv, monkeypatch):
    _x11(monkeypatch)
    _stub(stubenv, "xdotool", "printf 'WINDOW=zz\\nX=abc\\nWIDTH=-5\\n'; exit 0")
    _stub(stubenv, "xwininfo", "echo total nonsense; exit 0")
    assert winpos.locate(TTY, foreground=True)["method"] is None
    _stub(stubenv, "xdotool", "exit 9")
    _stub(stubenv, "xwininfo", "exit 9")
    assert winpos.locate(TTY, foreground=True)["method"] is None


def test_x11_no_tools_reports_no_tool(stubenv, monkeypatch):
    _x11(monkeypatch)
    monkeypatch.setenv("PATH", str(stubenv))  # empty dir
    r = winpos.locate(TTY, foreground=True)
    assert r["method"] is None and r["reason"] == "no-tool"


def test_background_never_runs_osascript_without_consent(stubenv, monkeypatch, tmp_path):
    _mac(monkeypatch)
    marker = tmp_path / "ran"
    _stub(stubenv, "osascript", "touch %s; echo '1,2,3,4'" % marker)
    r = winpos.locate(TTY, foreground=False)
    assert not marker.exists()
    assert r["method"] is None
    winpos.refresh_if_due(TTY, {"garden_glance": True}, {"garden_seen_ts": time.time()})
    assert not marker.exists()


@pytest.mark.parametrize("bad_tty", [None, "", "ttys003", "/dev/../etc/passwd", "/dev/tty;touch x", 5])
def test_bad_tty_never_raises_never_runs(stubenv, monkeypatch, tmp_path, bad_tty):
    _mac(monkeypatch)
    marker = tmp_path / "ran"
    _stub(stubenv, "osascript", "touch %s" % marker)
    winpos.refresh_if_due(bad_tty, {"garden_glance": True}, {"garden_seen_ts": time.time()})
    assert not marker.exists()


@pytest.mark.parametrize("seen", [None, "garbage", True, [], {}, float("nan"), -1])
def test_refresh_if_due_bad_seen_ts(stubenv, monkeypatch, seen):
    _mac(monkeypatch)
    _stub(stubenv, "osascript", "exit 1")
    winpos.refresh_if_due(TTY, {"garden_glance": True}, {"garden_seen_ts": seen})


# ---------- state / config ----------

def _write_state(obj):
    p = state.state_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        json.dump(obj, f)


def test_old_state_without_new_keys_loads():
    _write_state({"v": 1, "last_prompt_ts": 5.0, "counters": {}, "last_segment": "x"})
    st = state.load_state()
    assert st["garden_cursor"] is None and st["glance"] is None and st["garden_seen_ts"] == 0.0
    assert st["last_prompt_ts"] == 5.0


@pytest.mark.parametrize("bad", [{"garden_cursor": "x", "glance": 5, "garden_seen_ts": "no"},
                                 {"garden_cursor": [1], "glance": {"change": 1}, "garden_seen_ts": None},
                                 {"garden_cursor": [-1, 2], "glance": {"change": "a", "ts": "t", "x": "s"}},
                                 {"garden_cursor": [True, 2], "garden_seen_ts": True}])
def test_bad_new_state_keys_fall_back(bad):
    _write_state(bad)
    st = state.load_state()
    assert st["garden_cursor"] is None and st["glance"] is None and st["garden_seen_ts"] == 0.0


@pytest.mark.parametrize("val", ['"middle"', '"LEFT"', '""', "1", "true", "[]", "left", '"left" junk'])
def test_plant_side_invalid_rejected_quietly(tmp_path, capsys, val):
    p = tmp_path / "config.toml"
    p.write_text("plant_side = %s\nidle_minutes = 7\n" % val)
    cfg = config.load_config(str(p))
    assert cfg["plant_side"] == "right"
    out = capsys.readouterr()
    assert out.out == "" and out.err == ""


def test_plant_side_valid_and_garden_glance(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text('plant_side = "left"\ngarden_glance = false\n')
    cfg = config.load_config(str(p))
    assert cfg["plant_side"] == "left" and cfg["garden_glance"] is False
    p.write_text('garden_glance = "yes"\n')
    assert config.load_config(str(p))["garden_glance"] is True
