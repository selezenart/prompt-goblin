from __future__ import annotations

import json
import os
import stat
import subprocess
import sys

from prompt_goblin import state


def test_paths_use_xdg(tmp_path):
    assert state.state_dir() == str(tmp_path / "state" / "prompt-goblin")
    assert state.state_path().endswith("prompt-goblin/state.json")
    assert state.cache_path().endswith("prompt-goblin/config.cache.json")


def test_relative_xdg_ignored(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", "relative/dir")
    monkeypatch.setenv("HOME", str(tmp_path / "h"))
    assert state.state_dir() == str(tmp_path / "h" / ".local/state/prompt-goblin")


def test_missing_state_is_default():
    assert state.load_state() == state.DEFAULT_STATE


def test_default_is_not_shared():
    st = state.load_state()
    st["counters"]["pets"] = 9
    assert state.DEFAULT_STATE["counters"]["pets"] == 0


def _write(path, text):
    state.ensure_private_dir(os.path.dirname(path))
    with open(path, "w") as f:
        f.write(text)


def test_corrupt_wrongtype_future_state():
    for text in ("{not json", "[1,2]", '"x"', "", '{"v":2,"mood":"sad"}', '{"v":"1","mood":"sad"}'):
        _write(state.state_path(), text)
        assert state.load_state() == state.DEFAULT_STATE, text


def test_state_bad_key_falls_back_per_key():
    _write(state.state_path(), json.dumps({"v": 1, "mood": "grumpy", "mood_age": "x",
                                          "last_prompt_ts": 5.5,
                                          "counters": {"commands": 4, "fails": "no"},
                                          "last_segment": 3}))
    st = state.load_state()
    assert st["mood"] == "ok" and st["mood_age"] == 0 and st["last_prompt_ts"] == 5.5
    assert st["counters"] == {"commands": 4, "fails": 0, "commits": 0, "pets": 0}
    assert st["last_segment"] == ""


def test_roundtrip_modes_and_no_temp_left():
    st = state.load_state()
    st["mood"] = "sad"
    st["counters"]["fails"] = 3
    state.save_state(st)
    assert state.load_state()["mood"] == "sad"
    d = state.state_dir()
    assert stat.S_IMODE(os.stat(d).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(state.state_path()).st_mode) == 0o600
    assert os.listdir(d) == ["state.json"]


def test_save_state_swallows_errors(tmp_path, monkeypatch):
    blocker = tmp_path / "blocked"
    blocker.write_text("file")
    monkeypatch.setenv("XDG_STATE_HOME", str(blocker))
    state.save_state(state.load_state())  # must not raise


def test_cache_missing_corrupt_future():
    assert state.read_config_cache() == state.DEFAULT_CONFIG
    for text in ("{oops", "[]", '{"v":9,"idle_minutes":1}'):
        _write(state.cache_path(), text)
        assert state.read_config_cache() == state.DEFAULT_CONFIG


def test_cache_bad_key_type_defaults_only_that_key():
    _write(state.cache_path(), json.dumps({"v": 1, "idle_minutes": "ten", "mood_decay_prompts": 5,
                                          "commit_aliases": [1], "color": 1,
                                          "events": False, "happy_commands": ["make"],
                                          "show_exit_badge": False}))
    cfg = state.read_config_cache()
    assert cfg["idle_minutes"] == 10
    assert cfg["mood_decay_prompts"] == 5
    assert cfg["commit_aliases"] == ["gc", "gcm"]
    assert cfg["color"] is True
    assert cfg["events"] is False and cfg["show_exit_badge"] is False
    assert cfg["happy_commands"] == ["make"]


def test_cache_accepts_float_idle_rejects_nonpositive_and_bool():
    for val, want in ((0.05, 0.05), (0, 10), (-1, 10), (True, 10)):
        _write(state.cache_path(), json.dumps({"v": 1, "idle_minutes": val}))
        assert state.read_config_cache()["idle_minutes"] == want
    _write(state.cache_path(), json.dumps({"v": 1, "mood_decay_prompts": 0}))
    assert state.read_config_cache()["mood_decay_prompts"] == 3


def test_write_config_cache_roundtrip():
    cfg = dict(state.DEFAULT_CONFIG, idle_minutes=2, source=None)
    state.write_config_cache(cfg)
    assert state.read_config_cache()["idle_minutes"] == 2
    raw = json.load(open(state.cache_path()))
    assert raw["v"] == 1 and raw["source"] is None
    assert stat.S_IMODE(os.stat(state.cache_path()).st_mode) == 0o600


def test_existing_dir_mode_untouched(tmp_path):
    d = tmp_path / "pre"
    d.mkdir()
    os.chmod(str(d), 0o755)
    state.ensure_private_dir(str(d))
    assert stat.S_IMODE(os.stat(str(d)).st_mode) == 0o755


def test_concurrent_saves_valid_json(tmp_path):
    code = (
        "import sys; sys.path.insert(0, %r)\n"
        "from prompt_goblin import state\n"
        "for i in range(60):\n"
        "    st = state.load_state(); st['mood_age'] = i; st['last_segment'] = 'x' * 500\n"
        "    state.save_state(st)\n"
    ) % os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
    procs = [subprocess.Popen([sys.executable, "-c", code]) for _ in range(4)]
    assert [p.wait() for p in procs] == [0] * 4
    json.load(open(state.state_path()))
    assert [n for n in os.listdir(state.state_dir()) if n.endswith(".tmp")] == []


def test_no_forbidden_imports():
    code = ("import sys; sys.path.insert(0,'src'); import prompt_goblin.state; "
            "print([m for m in ('typing','tempfile','dataclasses','argparse') if m in sys.modules])")
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True,
                         cwd=os.path.join(os.path.dirname(__file__), "..")).stdout
    assert out.strip() == "[]"
