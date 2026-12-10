from __future__ import annotations

import json
import math
import os
import sys

import pytest

from prompt_goblin import config, state

SOW = '''idle_minutes = 10        # a decimal such as 0.5 is allowed
mood_decay_prompts = 3
commit_aliases = ["gc", "gcm"]
happy_commands = ["make", "cc", "gcc", "pytest", "norminette"]
log_commit_messages = true
events = true            # set false to stop writing the shared log
color = true
show_exit_badge = true
'''


@pytest.fixture(params=["auto", "fallback"])
def mode(request, monkeypatch):
    if request.param == "fallback":
        monkeypatch.setitem(sys.modules, "tomllib", None)  # import raises ImportError
    return request.param


def write(tmp_path, text):
    p = tmp_path / "config" / "prompt-goblin" / "config.toml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_sow_example_same_both_parsers(tmp_path, monkeypatch):
    p = write(tmp_path, SOW)
    a = config.load_config(p)
    monkeypatch.setitem(sys.modules, "tomllib", None)
    b = config.load_config(p)
    assert a == b == state.DEFAULT_CONFIG
    assert config.parse_flat_toml(SOW)["idle_minutes"] == 10


def test_fallback_really_used(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "tomllib", None)
    with pytest.raises(ImportError):
        import tomllib  # noqa: F401
    p = write(tmp_path, "idle_minutes = 0.5\n")
    assert config.load_config(p)["idle_minutes"] == 0.5


def test_comments_hash_in_strings_floats(tmp_path, mode):
    p = write(tmp_path, '# top\nidle_minutes = 0.05 # c\ncommit_aliases = ["a#b", "c" ] # x\n'
              'happy_commands = ["q\\"r", "t\\\\u",]\n\n')
    c = config.load_config(p)
    assert c["idle_minutes"] == 0.05
    assert c["commit_aliases"] == ["a#b", "c"]
    assert c["happy_commands"] == ['q"r', "t\\u"]


@pytest.mark.parametrize("text", [
    "idle_minutes = \n", "garbage\n", "[section]\nidle_minutes = 3\n",
    'commit_aliases = ["a"\n', "idle_minutes = 3 4\n", "idle_minutes = 'x'\n",
])
def test_bad_lines_give_defaults(tmp_path, mode, text):
    assert config.load_config(write(tmp_path, text)) == state.DEFAULT_CONFIG


def test_missing_and_binary_file(tmp_path, mode):
    assert config.load_config(str(tmp_path / "nope.toml")) == state.DEFAULT_CONFIG
    p = tmp_path / "bin.toml"
    p.write_bytes(b"\xff\xfe\x00\x01")
    assert config.load_config(str(p)) == state.DEFAULT_CONFIG


def test_unknown_keys_ignored(tmp_path, mode):
    c = config.load_config(write(tmp_path, "bogus = 1\ncolor = false\n"))
    assert "bogus" not in c
    assert c["color"] is False
    assert set(c) == set(state.DEFAULT_CONFIG)


@pytest.mark.parametrize("key,val,ok", [
    ("idle_minutes", 0.5, True), ("idle_minutes", 1440, True), ("idle_minutes", 1441, False),
    ("idle_minutes", 1e308, False), ("idle_minutes", float("inf"), False),
    ("idle_minutes", math.nan, False), ("idle_minutes", 0, False), ("idle_minutes", -1, False),
    ("idle_minutes", True, False), ("idle_minutes", "5", False),
    ("mood_decay_prompts", 5, True), ("mood_decay_prompts", 0, False),
    ("mood_decay_prompts", 2.5, False), ("mood_decay_prompts", True, False),
    ("commit_aliases", ["x"], True), ("commit_aliases", [1], False), ("commit_aliases", "x", False),
    ("happy_commands", [], True),
    ("color", False, True), ("events", 1, False), ("show_exit_badge", "yes", False),
    ("log_commit_messages", None, False),
])
def test_validate_per_key(key, val, ok):
    c = config.validate({"events": "bad", key: val})
    assert c[key] == (val if ok else state.DEFAULT_CONFIG[key])
    if key != "events":
        assert c["events"] is True  # one bad key does not hurt the others


HUGE = 10 ** 400


@pytest.mark.parametrize("key", sorted(state.DEFAULT_CONFIG))
@pytest.mark.parametrize("sign", [1, -1])
def test_huge_int_in_every_key_never_raises(key, sign):
    c = config.validate({key: sign * HUGE})       # must not raise
    if key == "mood_decay_prompts" and sign == 1:
        assert c[key] == HUGE                     # a huge positive count is a valid int
    else:
        assert c[key] == state.DEFAULT_CONFIG[key]


@pytest.mark.parametrize("key", sorted(state.DEFAULT_CONFIG))
def test_huge_int_in_toml_and_cache_never_raises(tmp_path, mode, key):
    write(tmp_path, "%s = %d\ncolor = false\n" % (key, HUGE))
    c = config.refresh_cache()                    # must not raise
    if key == "idle_minutes":
        assert c["idle_minutes"] == 10
    assert c["color"] is (False if key != "color" else c["color"])  # other keys survive
    raw = json.load(open(state.cache_path()))
    raw[key] = HUGE
    with open(state.cache_path(), "w") as f:
        f.write(json.dumps(raw))                 # json writes huge ints as plain digits
    config.refresh_cache()                        # corrupt cache value: repaired, no raise
    config.refresh_cache(force=True)


def test_huge_idle_minutes_keeps_other_keys(tmp_path, mode):
    write(tmp_path, "idle_minutes = %d\nmood_decay_prompts = 7\n" % HUGE)
    c = config.refresh_cache()
    assert c["idle_minutes"] == 10 and c["mood_decay_prompts"] == 7


def test_validate_non_dict():
    assert config.validate(None) == state.DEFAULT_CONFIG
    assert config.validate([1]) == state.DEFAULT_CONFIG


def test_idle_clamp_in_toml_and_cache_agree_with_mood(tmp_path, mode):
    from prompt_goblin import mood
    write(tmp_path, "idle_minutes = 99999\n")
    c = config.refresh_cache()
    assert c["idle_minutes"] == 10
    cached = json.load(open(state.cache_path()))
    assert cached["idle_minutes"] == 10
    assert mood.Cfg.from_dict(state.read_config_cache()).idle_s == 600
    write(tmp_path, "idle_minutes = nan\n")
    assert config.refresh_cache()["idle_minutes"] == 10
    write(tmp_path, "idle_minutes = 1440\n")
    assert config.refresh_cache()["idle_minutes"] == 1440


def test_refresh_writes_defaults_when_no_config(tmp_path):
    c = config.refresh_cache()
    assert c == state.DEFAULT_CONFIG
    raw = json.load(open(state.cache_path()))
    assert raw["source"] is None and raw["v"] == 1
    for k, v in state.DEFAULT_CONFIG.items():
        assert raw[k] == v
    assert state.read_config_cache() == state.DEFAULT_CONFIG


def test_refresh_only_when_stamp_changes(tmp_path):
    p = write(tmp_path, "idle_minutes = 3\n")
    assert config.refresh_cache()["idle_minutes"] == 3
    raw = json.load(open(state.cache_path()))
    st = os.stat(p)
    assert raw["source"] == {"mtime_ns": st.st_mtime_ns, "size": st.st_size}
    cp = state.cache_path()
    mt = os.stat(cp).st_mtime_ns
    os.utime(cp, ns=(mt - 5_000_000_000, mt - 5_000_000_000))
    before = os.stat(cp).st_mtime_ns
    assert config.refresh_cache()["idle_minutes"] == 3
    assert os.stat(cp).st_mtime_ns == before  # untouched
    # same size, new mtime -> rewrite
    with open(p, "w") as f:
        f.write("idle_minutes = 4\n")
    os.utime(p, ns=(st.st_mtime_ns + 7_000_000_000,) * 2)
    assert config.refresh_cache()["idle_minutes"] == 4
    assert os.stat(cp).st_mtime_ns != before
    assert json.load(open(cp))["idle_minutes"] == 4
    # size change -> rewrite
    with open(p, "w") as f:
        f.write("idle_minutes = 40\n")
    os.utime(p, ns=(st.st_mtime_ns + 7_000_000_000,) * 2)
    assert config.refresh_cache()["idle_minutes"] == 40


def test_refresh_after_config_removed(tmp_path):
    p = write(tmp_path, "idle_minutes = 3\n")
    config.refresh_cache()
    os.remove(p)
    assert config.refresh_cache() == state.DEFAULT_CONFIG
    assert json.load(open(state.cache_path()))["source"] is None


@pytest.mark.parametrize("content", ["{not json", "[]", "", '{"v":1}', '{"v":9,"source":null}'])
def test_refresh_repairs_corrupt_cache(tmp_path, content):
    state.ensure_private_dir(state.state_dir())
    with open(state.cache_path(), "w") as f:
        f.write(content)
    c = config.refresh_cache()
    assert c == state.DEFAULT_CONFIG
    raw = json.load(open(state.cache_path()))
    assert raw["v"] == 1 and raw["source"] is None and raw["idle_minutes"] == 10


def test_refresh_repairs_cache_with_bad_idle(tmp_path):
    config.refresh_cache()
    raw = json.load(open(state.cache_path()))
    raw["idle_minutes"] = 99999
    json.dump(raw, open(state.cache_path(), "w"))
    config.refresh_cache()
    assert json.load(open(state.cache_path()))["idle_minutes"] == 10


def test_force_rewrites(tmp_path):
    config.refresh_cache()
    cp = state.cache_path()
    mt = os.stat(cp).st_mtime_ns
    os.utime(cp, ns=(mt - 5_000_000_000,) * 2)
    before = os.stat(cp).st_mtime_ns
    config.refresh_cache(force=True)
    assert os.stat(cp).st_mtime_ns != before


def test_config_path_xdg(tmp_path, monkeypatch):
    assert config.config_path() == str(tmp_path / "config" / "prompt-goblin" / "config.toml")
    monkeypatch.setenv("XDG_CONFIG_HOME", "rel")
    monkeypatch.setenv("HOME", str(tmp_path / "h"))
    assert config.config_path() == str(tmp_path / "h" / ".config" / "prompt-goblin" / "config.toml")


def test_hot_path_does_not_import_config():
    import subprocess
    code = "import sys; import prompt_goblin.state, prompt_goblin.mood; assert 'prompt_goblin.config' not in sys.modules"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
