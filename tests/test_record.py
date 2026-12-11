"""T15: `goblin record` and the mood events of prompt/pet/feed/sleep (design 8, SOW 5.4 5.5 6)."""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

SRC = str(Path(__file__).resolve().parent.parent / "src")
GIT = shutil.which("git")
needs_git = pytest.mark.skipif(GIT is None, reason="git not installed")
CODE = "import sys;from prompt_goblin.cli import main;sys.exit(main(sys.argv[1:]))"


def validate_line(raw: str) -> dict:
    """Contract v1 check of one event line."""
    assert raw.endswith("\n") and len(raw.encode("utf-8")) <= 4095
    o = json.loads(raw)
    assert set(o) == {"v", "ts", "source", "event", "data"} and o["v"] == 1
    assert o["source"] == "prompt-goblin"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d", o["ts"]), o["ts"]
    d = o["data"]
    assert raw == json.dumps(o, ensure_ascii=False, separators=(",", ":")) + "\n"
    if o["event"] == "command":
        assert set(d) == {"name", "exit_code", "duration_ms"}
        assert d["name"] is None or (isinstance(d["name"], str) and 0 < len(d["name"]) <= 64)
        assert type(d["exit_code"]) is int and type(d["duration_ms"]) is int and d["duration_ms"] >= 0
    elif o["event"] == "norminette":
        assert set(d) == {"ok", "errors"} and isinstance(d["ok"], bool) and d["errors"] is None
    elif o["event"] == "commit":
        assert set(d) == {"repo", "branch", "hash", "message"}
        assert re.fullmatch(r"[0-9a-f]{7,40}", d["hash"])
        assert d["message"] is None or isinstance(d["message"], str)
    elif o["event"] == "mood":
        assert set(d) == {"mood"} and d["mood"] in ("ok", "happy", "love", "sad", "panic", "sleepy")
    else:
        raise AssertionError("unknown event " + o["event"])
    return o


class Env:
    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        self.log = tmp_path / "events.jsonl"
        self.cwd = tmp_path / "cwd"
        self.cwd.mkdir()
        self.monkeypatch = monkeypatch
        monkeypatch.setenv("PYTHONPATH", SRC)
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
        monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
        monkeypatch.delenv("GOBLIN_DEBUG", raising=False)
        monkeypatch.delenv("NO_COLOR", raising=False)

    def run(self, *args, cwd=None):
        r = subprocess.run([sys.executable, "-c", CODE, *args], capture_output=True, text=True,
                           cwd=str(cwd or self.cwd), stdin=subprocess.DEVNULL, env=dict(os.environ))
        assert r.returncode == 0
        return r

    def record(self, exit=0, w1="", w2="", dur=5, cwd=None):
        r = self.run("record", "--exit=%s" % exit, "--w1=%s" % w1, "--w2=%s" % w2,
                     "--duration=%s" % dur, cwd=cwd)
        assert r.stdout == "" and r.stderr == ""
        return r

    def prompt(self, exit=0, w1="ls", w2="", idle=0):
        return self.run("prompt", "--shell=zsh", "--exit=%s" % exit, "--w1=" + w1, "--w2=" + w2,
                        "--idle-s=%s" % idle)

    def events(self):
        if not self.log.exists():
            return []
        return [validate_line(l + "\n") for l in self.log.read_text(encoding="utf-8").splitlines()]

    def kinds(self):
        return [(o["event"], o["data"]) for o in self.events()]

    def config(self, **kw):
        from prompt_goblin import state
        state.write_config_cache(dict(state.DEFAULT_CONFIG, **kw))

    def state_file(self):
        return self.tmp / "state" / "prompt-goblin" / "state.json"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(SRC)
    return Env(tmp_path, monkeypatch)


def make_repo(path: Path, msg="x"):
    path.mkdir(parents=True, exist_ok=True)
    g = lambda *a: subprocess.run([GIT, *a], cwd=str(path), capture_output=True, text=True, check=True,
                                  env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e.x",
                                           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@e.x"))
    g("init", "-q", "-b", "main")
    g("commit", "-q", "--allow-empty", "-m", msg)
    return g


# ---------------------------------------------------------------- command events
def test_command_event(env):
    env.record(exit=2, w1="make", dur=5300)
    assert env.kinds() == [("command", {"name": "make", "exit_code": 2, "duration_ms": 5300})]
    assert not env.state_file().exists(), "record never creates state.json"


def test_exit_127_name_null_and_word_not_logged(env):
    env.record(exit=127, w1="hunter2typo", w2="s3cr3t")
    assert env.kinds() == [("command", {"name": None, "exit_code": 127, "duration_ms": 5})]
    assert "hunter2typo" not in env.log.read_text() and "s3cr3t" not in env.log.read_text()


def test_unrecognised_word_empty_w1_gives_null_whatever_exit(env):
    env.record(exit=0, w1="", w2="")
    env.record(exit=1, w1="", w2="")
    assert [d["name"] for _, d in env.kinds()] == [None, None]


def test_name_capped_at_64(env):
    env.record(w1="a" * 100)
    assert env.kinds()[0][1]["name"] == "a" * 64


def test_signal_exit_writes_command_event_but_no_mood_event(env):
    env.record(exit=130, w1="sleep")
    env.prompt(exit=130, w1="sleep")
    assert env.kinds() == [("command", {"name": "sleep", "exit_code": 130, "duration_ms": 5})]


def test_negative_or_bad_duration_clamped(env):
    env.record(w1="ls", dur=-7)
    env.record(w1="ls", dur="nan")
    assert [d["duration_ms"] for _, d in env.kinds()] == [0, 0]


# ---------------------------------------------------------------- norminette
def test_norminette_event(env):
    env.record(exit=1, w1="norminette")
    env.record(exit=0, w1="norminette")
    ev = env.kinds()
    assert [k for k, _ in ev] == ["command", "norminette", "command", "norminette"]
    assert ev[1][1] == {"ok": False, "errors": None} and ev[3][1] == {"ok": True, "errors": None}


# ---------------------------------------------------------------- commits
@needs_git
def test_commit_event_and_git_only_for_successful_commit(env, tmp_path):
    repo = tmp_path / "libft"
    make_repo(repo, "fix: leak in ft_split")
    log = tmp_path / "gitcalls.log"
    stub = tmp_path / "stubbin"
    stub.mkdir()
    g = stub / "git"
    g.write_text('#!/bin/sh\necho called >> "%s"\nexec "%s" "$@"\n' % (log, GIT))
    g.chmod(g.stat().st_mode | stat.S_IXUSR)
    env.monkeypatch.setenv("PATH", "%s:%s" % (stub, os.environ["PATH"]))
    env.record(exit=0, w1="ls", cwd=repo)
    env.record(exit=1, w1="git", w2="commit", cwd=repo)       # failed commit
    env.record(exit=0, w1="git", w2="status", cwd=repo)
    assert not log.exists(), "git must not run unless a commit succeeded"
    env.record(exit=0, w1="git", w2="commit", cwd=repo)
    assert log.exists()
    k = env.kinds()
    assert [e for e, _ in k].count("commit") == 1
    c = k[-1][1]
    assert k[-1][0] == "commit" and c["repo"] == "libft" and c["branch"] == "main"
    assert c["message"] == "fix: leak in ft_split" and re.fullmatch(r"[0-9a-f]{7,}", c["hash"])


@needs_git
def test_commit_alias_detached_and_amend(env, tmp_path):
    repo = tmp_path / "r"
    g = make_repo(repo, "one")
    env.record(w1="gc", cwd=repo)
    first = env.kinds()[-1][1]["hash"]
    g("commit", "-q", "--amend", "--allow-empty", "-m", "two")
    env.record(w1="git", w2="commit", cwd=repo)
    amended = env.kinds()[-1][1]
    assert amended["hash"] != first and amended["message"] == "two"
    g("checkout", "-q", "--detach")
    env.record(w1="gcm", cwd=repo)
    assert env.kinds()[-1][1]["branch"] == "HEAD"


@needs_git
def test_commit_outside_a_repo_gives_only_command_event(env):
    env.record(w1="git", w2="commit")
    assert [k for k, _ in env.kinds()] == ["command"]


@needs_git
def test_log_commit_messages_false_gives_null(env, tmp_path):
    repo = tmp_path / "r"
    make_repo(repo, "private subject")
    env.config(log_commit_messages=False)
    env.record(w1="git", w2="commit", cwd=repo)
    assert env.kinds()[-1][1]["message"] is None
    assert "private subject" not in env.log.read_text()


def _write_toml(tmp_path, text):
    d = tmp_path / "config" / "prompt-goblin"
    d.mkdir(parents=True, exist_ok=True)
    (d / "config.toml").write_text(text)


def test_config_toml_events_false_stops_record_end_to_end(env, tmp_path):
    """T19 carry-over: record must refresh config.cache.json from config.toml itself."""
    _write_toml(tmp_path, "events = false\n")
    env.record(exit=0, w1="make")
    assert not env.log.exists()
    _write_toml(tmp_path, "events = true\n")       # editing the file takes effect on the next record
    env.record(exit=0, w1="make")
    assert [k for k, _ in env.kinds()] == ["command"]


@needs_git
def test_config_toml_log_commit_messages_false_end_to_end(env, tmp_path):
    repo = tmp_path / "r"
    make_repo(repo, "private subject")
    _write_toml(tmp_path, "log_commit_messages = false\n")
    env.record(w1="git", w2="commit", cwd=repo)
    assert env.kinds()[-1][0] == "commit" and env.kinds()[-1][1]["message"] is None
    assert "private subject" not in env.log.read_text()


@needs_git
def test_long_commit_message_cut_to_fit(env, tmp_path):
    repo = tmp_path / "r"
    make_repo(repo, "é" * 3000)
    env.record(w1="git", w2="commit", cwd=repo)       # validate_line checks <= 4095 bytes
    m = env.kinds()[-1][1]["message"]
    assert m and set(m) == {"é"}


# ---------------------------------------------------------------- events = false, broken log
def test_events_false_writes_nothing(env, tmp_path):
    env.config(events=False)
    env.record(exit=1, w1="norminette")
    env.prompt(exit=1, w1="false")
    env.run("pet")
    assert not env.log.exists() and not (tmp_path / "data").exists()


def test_record_never_prints_or_raises_with_broken_log(env, tmp_path):
    env.log.mkdir()                                    # the log path is a directory
    r = env.record(exit=1, w1="make")
    assert r.returncode == 0
    env.monkeypatch.setenv("USELESS_FRIENDS_EVENTS", "/proc/nope/x/events.jsonl")
    env.record(exit=1, w1="make")
    ro = tmp_path / "ro"
    ro.mkdir()
    ro.chmod(0o500)
    try:
        env.monkeypatch.setenv("USELESS_FRIENDS_EVENTS", str(ro / "sub" / "events.jsonl"))
        env.record(exit=1, w1="make")
    finally:
        ro.chmod(0o700)


@pytest.mark.parametrize("argv", [
    [], ["--exit"], ["--exit=abc"], ["--exit=" + "9" * 5000], ["--bogus", "x"], ["garbage", "-h", "--help"],
    ["--exit=1", "--w1"], ["--exit=0", "--w1=\x01\xff", "--duration=zz"], ["--"],
])
def test_record_garbage_argv_silent(env, argv):
    r = env.run("record", *argv)
    assert r.stdout == "" and r.stderr == ""
    env.events()                                      # whatever was written is valid


def test_record_creates_log_0600_and_dir_0700(env, tmp_path):
    p = tmp_path / "fresh" / "uf" / "events.jsonl"
    env.monkeypatch.setenv("USELESS_FRIENDS_EVENTS", str(p))
    env.record(w1="ls")
    assert stat.S_IMODE(p.stat().st_mode) == 0o600 and stat.S_IMODE(p.parent.stat().st_mode) == 0o700


def test_record_trims_big_log(env):
    line = json.dumps({"v": 1, "ts": "2026-12-09T21:40:00+01:00", "source": "prompt-goblin",
                       "event": "command", "data": {"name": "x", "exit_code": 0, "duration_ms": 1}}) + "\n"
    env.log.write_text(line * 30000)
    assert env.log.stat().st_size > 1_048_576
    env.record(w1="ls")
    assert len(env.log.read_text().splitlines()) <= 2001


# ---------------------------------------------------------------- mood events
def test_prompt_mood_event_only_on_persisted_change(env):
    env.prompt(exit=0, w1="ls")                       # ok -> ok
    assert env.events() == []
    env.prompt(exit=1, w1="false")                    # ok -> sad
    env.prompt(exit=1, w1="false")                    # sad -> sad
    assert env.kinds() == [("mood", {"mood": "sad"})]
    env.prompt(exit=0, w1="git", w2="commit")
    assert env.kinds()[-1] == ("mood", {"mood": "love"})
    assert len(env.events()) == 2


def test_no_mood_event_for_display_only_snort_and_sleepy(env):
    env.prompt(exit=0, w1="ls", idle=100000)          # snort (display only)
    env.run("prompt", "--shell=zsh", "--no-cmd", "--idle-s=100000")   # live sleepy
    assert env.events() == []
    assert json.loads(env.state_file().read_text())["mood"] == "ok"


def test_signal_exit_no_mood_event_even_after_change(env):
    env.prompt(exit=1, w1="false")
    env.prompt(exit=130, w1="sleep")
    assert env.kinds() == [("mood", {"mood": "sad"})]


def test_goblin_own_command_no_mood_event(env):
    env.prompt(exit=1, w1="goblin")
    assert env.events() == []


@pytest.mark.parametrize("cmd", ["pet", "feed", "sleep"])
def test_config_toml_events_false_respected_by_pet_feed_sleep(env, tmp_path, cmd):
    _write_toml(tmp_path, "events = false\n")
    r = env.run(cmd)
    assert r.stderr == "" and not env.log.exists()


@pytest.mark.parametrize("cmd,mood", [("pet", "love"), ("feed", "love"), ("sleep", "sleepy")])
def test_pet_feed_sleep_emit_mood_event(env, cmd, mood):
    r = env.run(cmd)
    assert r.stderr == ""
    assert env.kinds() == [("mood", {"mood": mood})]
    env.run(cmd)                                       # no change -> no second event
    assert len(env.events()) == 1
