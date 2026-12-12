"""T22d: garden tail reader, direction rule, new config/state keys."""
import builtins
import json
import os

import pytest

from prompt_goblin import config, glance, state


def ev(change="grow", x=10, y=20, source="commit-garden", v=1, ts="2026-12-11T10:00:00+01:00"):
    return json.dumps({"v": v, "ts": ts, "source": source, "event": "garden",
                       "data": {"stage": 3, "health": 0.5, "change": change, "x": x, "y": y, "screen": None}})


def cmdline():
    return json.dumps({"v": 1, "ts": "t", "source": "prompt-goblin", "event": "command", "data": {}})


def mk(tmp_path, lines, tail_newline=True):
    p = tmp_path / "events.jsonl"
    p.write_text("\n".join(lines) + ("\n" if tail_newline else ""))
    return str(p)


def append(path, lines):
    with open(path, "a") as f:
        f.write("\n".join(lines) + "\n")


def end_cursor(path):
    s = os.stat(path)
    return [s.st_ino, s.st_size]


def test_no_cursor_jumps_to_end_no_replay(tmp_path):
    p = mk(tmp_path, [ev()])
    latest, cur = glance.read_garden(p, None)
    assert latest is None and cur == end_cursor(p)


def test_new_event_after_cursor(tmp_path):
    p = mk(tmp_path, [ev("grow")])
    _, cur = glance.read_garden(p, None)
    append(p, [cmdline(), ev("wilt", 5, None), cmdline()])
    latest, cur2 = glance.read_garden(p, cur)
    assert latest["change"] == "wilt" and latest["x"] == 5 and latest["y"] is None
    assert cur2 == end_cursor(p)


def test_newest_wins(tmp_path):
    p = mk(tmp_path, [cmdline()])
    _, cur = glance.read_garden(p, None)
    append(p, [ev("grow"), ev("replant")])
    latest, _ = glance.read_garden(p, cur)
    assert latest["change"] == "replant"


def test_unchanged_never_opens(tmp_path, monkeypatch):
    p = mk(tmp_path, [ev()])
    _, cur = glance.read_garden(p, None)

    def boom(*a, **k):
        raise AssertionError("open called")
    monkeypatch.setattr(builtins, "open", boom)
    monkeypatch.setattr(os, "open", boom)
    assert glance.read_garden(p, cur) == (None, cur)


def test_partial_line_not_consumed(tmp_path):
    p = mk(tmp_path, [cmdline()])
    _, cur = glance.read_garden(p, None)
    half = ev("grow")
    with open(p, "a") as f:
        f.write(half[:30])
    latest, cur2 = glance.read_garden(p, cur)
    assert latest is None and cur2[1] == cur[1]
    with open(p, "a") as f:
        f.write(half[30:] + "\n")
    latest, cur3 = glance.read_garden(p, cur2)
    assert latest["change"] == "grow" and cur3 == end_cursor(p)


def test_trim_or_inode_change_jumps_to_end(tmp_path):
    p = mk(tmp_path, [ev(), ev()])
    _, cur = glance.read_garden(p, None)
    open(p, "w").write(ev("wilt") + "\n")  # smaller: trimmed
    latest, cur2 = glance.read_garden(p, cur)
    assert latest is None and cur2 == end_cursor(p)
    latest, _ = glance.read_garden(p, [cur2[0] + 1, 0])  # other inode
    assert latest is None


def test_trim_rereads_new_file_skipping_seen(tmp_path):
    p = mk(tmp_path, [ev(ts="2026-12-11T09:00:00+01:00"), ev(ts="2026-12-11T09:30:00+01:00")])
    _, cur = glance.read_garden(p, None)
    seen = glance._iso_epoch("2026-12-11T10:00:00+01:00")
    new = str(tmp_path / "n")
    with open(new, "w") as f:
        f.write(ev("grow", ts="2026-12-11T09:30:00+01:00") + "\n" + ev("wilt", ts="2026-12-11T10:00:01+01:00") + "\n")
    os.replace(new, p)
    os.utime(p, (seen + 60, seen + 60))  # the trim just happened: mtime is "now" for the age window
    latest, cur2 = glance.read_garden(p, cur, seen)
    assert latest["change"] == "wilt" and cur2 == end_cursor(p)
    latest, _ = glance.read_garden(p, [cur2[0] + 1, 0], glance._iso_epoch("2026-12-11T10:00:01+01:00"))
    assert latest is None  # nothing replays


def _trim_with(tmp_path, tail_lines, mtime):
    p = mk(tmp_path, [ev(ts="2026-12-01T09:00:00+01:00"), ev(ts="2026-12-01T09:10:00+01:00")])
    _, cur = glance.read_garden(p, None)
    new = str(tmp_path / "n")
    with open(new, "w") as f:
        f.write("\n".join(tail_lines) + "\n")
    os.replace(new, p)
    os.utime(p, (mtime, mtime))
    return p, cur


def test_trim_default_seen_ts_does_not_replay_old_event(tmp_path):
    old = "2026-12-01T09:10:00+01:00"  # 10 days before the trim
    p, cur = _trim_with(tmp_path, [ev("wilt", ts=old)], glance._iso_epoch(old) + 10 * 86400)
    assert glance.read_garden(p, cur, 0.0)[0] is None


def test_trim_old_event_dropped_even_with_old_seen_ts(tmp_path):
    old = "2026-12-01T09:10:00+01:00"
    mt = glance._iso_epoch(old) + 10 * 86400
    p, cur = _trim_with(tmp_path, [ev("grow", ts="2026-12-11T09:00:00Z"), ev("wilt", ts=old)], mt)
    latest, _ = glance.read_garden(p, cur, 5.0)
    assert latest["change"] == "grow"


def test_trim_recent_event_still_read(tmp_path):
    t = "2026-12-11T10:00:00+01:00"
    p, cur = _trim_with(tmp_path, [ev("wilt", ts=t)], glance._iso_epoch(t) + 60)
    assert glance.read_garden(p, cur, 5.0)[0]["change"] == "wilt"


def test_side_for_rejects_future_ts():
    win = {"x": 0, "w": 100, "ts": 1_000_000 + 3600}
    assert glance.side_for(win, 900, 5, "left", now=1_000_000) == "left"  # 1 h in the future: default
    win["ts"] = 1_000_000 + 60  # small skew is fine
    assert glance.side_for(win, 900, 5, "left", now=1_000_000) == "right"


def test_iso_epoch():
    assert glance._iso_epoch("1970-01-02T00:00:00Z") == 86400.0
    assert glance._iso_epoch("2026-12-11T10:00:00+01:00") == glance._iso_epoch("2026-12-11T09:00:00Z")
    assert glance._iso_epoch("garbage") is None


@pytest.mark.parametrize("change", ["bloom", "", "GROW", "grow\x1b[2J", 3])
def test_unknown_change_ignored(tmp_path, change):
    p = mk(tmp_path, [cmdline()])
    _, cur = glance.read_garden(p, None)
    append(p, [ev(change)])
    assert glance.read_garden(p, cur)[0] is None


@pytest.mark.parametrize("ts", ["2026\x1b]0;x\x07", "a" * 41, "caf\u00e9", "t\n", 5])
def test_bad_ts_stored_empty(tmp_path, ts):
    p = mk(tmp_path, [cmdline()])
    _, cur = glance.read_garden(p, None)
    append(p, [ev(ts=ts)])
    latest, _ = glance.read_garden(p, cur)
    assert latest["change"] == "grow" and latest["ts"] == ""


def test_window_start_on_line_start_keeps_first_line(tmp_path):
    p = mk(tmp_path, [cmdline()])
    _, cur = glance.read_garden(p, None)
    base = json.loads(ev("replant"))
    base["pad"] = ""
    pad = glance._MAX_READ - 1 - len(json.dumps(base))
    base["pad"] = "p" * pad
    first = json.dumps(base)
    assert len(first) == glance._MAX_READ - 1
    with open(p, "a") as f:
        f.write("x" * 50 + "\n" + first + "\n")  # window start == first line start
    latest, _ = glance.read_garden(p, cur)
    assert latest is not None and latest["change"] == "replant"


def test_missing_file(tmp_path):
    p = str(tmp_path / "none.jsonl")
    assert glance.read_garden(p, [1, 2]) == (None, None)
    assert glance.read_garden(p, None) == (None, None)


@pytest.mark.parametrize("line", [
    ev(source="other"), ev(v=2), ev(change=None), "not json garden", '{"event":"garden"}',
    '["garden"]', ev(v=True),
])
def test_invalid_garden_skipped(tmp_path, line):
    p = mk(tmp_path, [cmdline()])
    _, cur = glance.read_garden(p, None)
    append(p, [line])
    latest, cur2 = glance.read_garden(p, cur)
    assert latest is None and cur2 == end_cursor(p)


def test_bad_xy_become_null(tmp_path):
    p = mk(tmp_path, [cmdline()])
    _, cur = glance.read_garden(p, None)
    append(p, [ev(x="a", y=True)])
    latest, _ = glance.read_garden(p, cur)
    assert latest["x"] is None and latest["y"] is None


def test_reads_at_most_8kb(tmp_path):
    p = mk(tmp_path, [cmdline()])
    _, cur = glance.read_garden(p, None)
    append(p, [ev("grow")] + ["x" * 100] * 200)
    latest, cur2 = glance.read_garden(p, cur)
    assert latest is None and cur2 == end_cursor(p)


def test_imports_only_os_json():
    import re
    src = open(glance.__file__).read()
    mods = set(re.findall(r"^\s*(?:import|from)\s+(\w+)", src, re.M))
    assert mods <= {"os", "json", "__future__"}


@pytest.mark.parametrize("win,gx,gy,ps,want", [
    ({"x": 100, "y": 0, "w": 200}, 500, 1, "left", "right"),
    ({"x": 100, "y": 0, "w": 200}, 50, 1, "right", "left"),
    ({"x": 100, "y": 0, "w": 200}, 200, 1, "left", "left"),
    ({"x": 100, "y": 0, "w": 200}, 200, 1, "right", "right"),
    (None, 500, 1, "left", "left"),
    ({"x": 100, "y": 0, "w": 200}, None, None, "left", "left"),
    ({"x": None, "y": 0, "w": 200}, 500, 1, "left", "left"),
    ({"x": "a", "y": 0, "w": 200}, 500, 1, "left", "left"),
    ({}, 500, 1, "right", "right"),
    ({"x": 100, "y": 0, "w": 200}, 500, 1, "bogus", "right"),
    ({"x": 100, "y": 0, "w": 200}, 200, 1, "bogus", "right"),
])
def test_side_for(win, gx, gy, ps, want):
    assert glance.side_for(win, gx, gy, ps) == want


def test_side_for_stale_cache():
    now = 1_000_000.0
    w = {"x": 100, "y": 0, "w": 200}
    assert glance.side_for(dict(w, ts=now - 60), 500, 1, "left", now) == "right"
    assert glance.side_for(dict(w, ts=now - 86401), 500, 1, "left", now) == "left"
    assert glance.side_for(dict(w), 500, 1, "left", now) == "left"  # no ts
    assert glance.side_for({"method": None, "ts": now}, 500, 1, "left", now) == "left"


def test_state_glance_rejects_bad_change_and_ts(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    for g in ({"change": "bloom", "x": 1, "y": 1, "ts": "t"}, {"change": "grow", "x": 1, "y": 1, "ts": "\x1b[2J"},
              {"change": "grow", "x": 1, "y": 1, "ts": "a" * 41}):
        state.atomic_write_json(state.state_path(), {"v": 1, "glance": g})
        assert state.load_state()["glance"] is None


def test_config_keys():
    d = state.DEFAULT_CONFIG
    assert d["plant_side"] == "right" and d["garden_glance"] is True
    assert config.validate({"plant_side": "left"})["plant_side"] == "left"
    assert config.validate({"plant_side": "up"})["plant_side"] == "right"
    assert config.validate({"plant_side": 3})["plant_side"] == "right"
    assert config.validate({"garden_glance": False})["garden_glance"] is False
    assert config.validate({"garden_glance": "no"})["garden_glance"] is True


def test_state_defaults_and_old_file(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    st = state.load_state()
    assert st["garden_cursor"] is None and st["glance"] is None and st["garden_seen_ts"] == 0.0
    state.atomic_write_json(state.state_path(), {"v": 1, "mood": "happy", "mood_age": 1})
    st = state.load_state()
    assert st["mood"] == "happy" and st["garden_cursor"] is None and st["glance"] is None


def test_state_roundtrip_and_validation(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    g = {"change": "grow", "x": 1, "y": None, "ts": "2026-12-11T10:00:00+01:00"}
    st = state.load_state()
    st.update(garden_cursor=[5, 9], glance=g, garden_seen_ts=12.5)
    assert state.save_state(st)
    st2 = state.load_state()
    assert st2["garden_cursor"] == [5, 9] and st2["glance"] == g and st2["garden_seen_ts"] == 12.5
    for bad in ([1], [1, -2], ["a", 1], "x", [True, 1], [1, 2, 3]):
        state.atomic_write_json(state.state_path(), {"v": 1, "garden_cursor": bad})
        assert state.load_state()["garden_cursor"] is None
    for bad in ({"change": 1, "x": 1, "y": 1, "ts": "t"}, {"change": "grow", "x": "a", "y": 1, "ts": "t"},
                "x", {"change": "grow"}):
        state.atomic_write_json(state.state_path(), {"v": 1, "glance": bad})
        assert state.load_state()["glance"] is None
    state.atomic_write_json(state.state_path(), {"v": 1, "garden_seen_ts": "x"})
    assert state.load_state()["garden_seen_ts"] == 0.0


@pytest.mark.parametrize("bad", [10 ** 400, -10 ** 400, 1e300, float("nan"), float("inf")])
def test_parse_rejects_huge_or_nonfinite_coordinates(bad):
    import json as _j
    line = _j.dumps({"v": 1, "ts": "2026-12-11T10:00:00+00:00", "source": "commit-garden", "event": "garden",
                     "data": {"change": "grow", "x": bad, "y": 5}}, allow_nan=True)
    got = glance._parse(line)
    assert got is not None and got["x"] is None and got["y"] == 5
