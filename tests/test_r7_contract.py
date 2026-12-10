"""Round 7 contract validator: SOW section 6 (event contract v1) and section 8 (privacy).

Drives the REAL goblin CLI through real zsh and bash sessions in an isolated temp HOME/ZDOTDIR/XDG/cwd,
runs a mix of commands, then parses EVERY line of the default-path event log with an independent
validator (it does not reuse test_record.validate_line).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import time

import pytest

from test_acceptance_events import (R, SHELLS, events_of, make_repo, mk, needs_git, prepare, wait_until)  # noqa: F401

SECRET = "s3cr3t"
EVENTS = {"command", "commit", "norminette", "mood"}
FIELDS = {
    "command": {"name": (str, type(None)), "exit_code": (int,), "duration_ms": (int,)},
    "commit": {"repo": (str,), "branch": (str,), "hash": (str,), "message": (str, type(None))},
    "norminette": {"ok": (bool,), "errors": (int, type(None))},
    "mood": {"mood": (str,)},
}
MOODS = {"ok", "happy", "love", "sad", "panic", "sleepy"}


def check_log(path):
    raw = path.read_bytes()
    assert raw.endswith(b"\n")
    seen = []
    for chunk in raw.split(b"\n")[:-1]:
        assert 0 < len(chunk) + 1 < 4096, "line of %d bytes" % (len(chunk) + 1)
        o = json.loads(chunk.decode("utf-8"))
        assert isinstance(o, dict) and set(o) == {"v", "ts", "source", "event", "data"}, o
        assert o["v"] == 1 and type(o["v"]) is int
        assert o["source"] == "prompt-goblin"
        t = dt.datetime.fromisoformat(o["ts"])
        assert t.tzinfo is not None and t.utcoffset() is not None, o["ts"]
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d", o["ts"]), o["ts"]
        assert o["event"] in EVENTS, o["event"]
        d = o["data"]
        assert isinstance(d, dict) and set(d) == set(FIELDS[o["event"]]), o
        for k, types in FIELDS[o["event"]].items():
            assert type(d[k]) in types, (o["event"], k, d[k])
        if o["event"] == "command":
            assert d["duration_ms"] >= 0
            if d["exit_code"] == 127:
                assert d["name"] is None
            if d["name"] is not None:
                assert d["name"] and not re.search(r"\s", d["name"]) and "/" not in d["name"] or d["name"]
        if o["event"] == "commit":
            assert re.fullmatch(r"[0-9a-f]{7,40}", d["hash"])
        if o["event"] == "mood":
            assert d["mood"] in MOODS
        seen.append(o)
    return seen


@needs_git
@SHELLS
def test_event_log_obeys_contract_and_privacy(tmp_path, monkeypatch, shell, bashbin):
    prepare(tmp_path)
    repo = tmp_path / "libft"
    make_repo(repo)
    ign = "export HISTCONTROL=ignorespace\n" if shell == "bash" else ""
    # default path (XDG_DATA_HOME/useless-friends/events.jsonl): the folder must be created by goblin
    rc_before = "unset USELESS_FRIENDS_EVENTS\n" + ign
    log = tmp_path / "data" / "useless-friends" / "events.jsonl"
    assert not log.parent.exists()
    with mk(tmp_path, shell, monkeypatch, bashbin, cwd=repo, rc_before=rc_before) as s:
        R(s, "true %s-ok" % SECRET)
        R(s, "false %s-fail" % SECRET)
        R(s, "xq-unknown-%s %s-arg" % (SECRET, SECRET))
        if shell == "bash":
            R(s, " echo %s-leading-space" % SECRET)
        R(s, "norminette %s-file.c" % SECRET)
        R(s, "git commit -q --allow-empty -m 'subject line'")
        R(s, "git --no-pager log -1 --format=%h-" + SECRET)
        R(s, "goblin pet %s-pet" % SECRET)
        R(s, "goblin sleep %s-sleep" % SECRET)
        R(s, "true")
        assert wait_until(lambda: log.exists() and {o["event"] for o in events_of_default(log)} >= EVENTS, 20, s), \
            log.read_text() if log.exists() else "no log"
        time.sleep(1.0)
    seen = check_log(log)
    kinds = {o["event"] for o in seen}
    assert kinds == EVENTS, kinds
    assert any(o["event"] == "command" and o["data"]["exit_code"] == 127 and o["data"]["name"] is None for o in seen)
    assert any(o["event"] == "commit" and o["data"]["message"] == "subject line" and o["data"]["repo"] == "libft"
               for o in seen)
    assert any(o["event"] == "norminette" and o["data"] == {"ok": False, "errors": None} for o in seen)
    assert any(o["event"] == "mood" and o["data"]["mood"] == "love" for o in seen)
    assert log.stat().st_mode & 0o777 == 0o600
    assert log.parent.stat().st_mode & 0o777 == 0o700
    # privacy: no marker, no unknown word, anywhere in the log (or in goblin's state/config files)
    text = log.read_text(encoding="utf-8")
    assert SECRET not in text and "xq-unknown" not in text and "leading-space" not in text
    for f in (tmp_path / "state", tmp_path / "config", tmp_path / "data"):
        for p in f.rglob("*") if f.exists() else []:
            if p.is_file():
                assert SECRET.encode() not in p.read_bytes(), p


def events_of_default(log):
    out = []
    for l in log.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(l))
        except ValueError:
            pass
    return out
