from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import textwrap

from prompt_goblin import events

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")


def test_line_format():
    line = events.make_line("command", {"name": "make", "exit_code": 2, "duration_ms": 5300},
                            ts="2026-12-09T21:40:00+01:00")
    assert line == (b'{"v":1,"ts":"2026-12-09T21:40:00+01:00","source":"prompt-goblin",'
                    b'"event":"command","data":{"name":"make","exit_code":2,"duration_ms":5300}}\n')


def test_default_ts_has_offset():
    o = json.loads(events.make_line("mood", {"mood": "panic"}))
    assert list(o) == ["v", "ts", "source", "event", "data"]
    ts = o["ts"]
    assert len(ts) == 25 and ts[10] == "T" and ts[-6] in "+-" and ts[-3] == ":"


def test_env_overrides_path(tmp_path, monkeypatch):
    p = tmp_path / "x" / "e.jsonl"
    monkeypatch.setenv("USELESS_FRIENDS_EVENTS", str(p))
    assert events.events_path() == str(p)
    assert events.append_event("mood", {"mood": "ok"})
    assert p.exists()


def test_default_path(monkeypatch, tmp_path):
    monkeypatch.delenv("USELESS_FRIENDS_EVENTS")
    assert events.events_path() == str(tmp_path / "data" / "useless-friends" / "events.jsonl")


def test_cap_truncates_message_on_utf8_boundary():
    msg = "é" * 5000
    line = events.make_line("commit", {"repo": "r", "branch": "b", "hash": "abc1234", "message": msg})
    assert len(line) <= 4095
    o = json.loads(line.decode("utf-8"))
    assert o["data"]["message"] and set(o["data"]["message"]) == {"é"}
    assert len(line) > 4000


def test_cap_with_escapes_and_emoji():
    msg = '"\n' * 3000 + "😀" * 2000
    line = events.make_line("commit", {"message": msg})
    assert len(line) <= 4095
    json.loads(line.decode("utf-8"))


def test_oversize_without_message_dropped():
    assert events.make_line("command", {"name": "x" * 5000}) is None
    assert events.make_line("commit", {"message": None, "repo": "x" * 5000}) is None


def test_perms_new(tmp_path):
    p = tmp_path / "new" / "uf" / "e.jsonl"
    assert events.append_event("mood", {"mood": "ok"}, str(p))
    assert stat.S_IMODE(os.stat(p.parent).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600


def test_perms_fchmod_loose_file(tmp_path):
    p = tmp_path / "e.jsonl"
    p.write_text("")
    os.chmod(p, 0o666)
    assert events.append_event("mood", {"mood": "ok"}, str(p))
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600


def test_existing_folder_not_chmodded(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    os.chmod(d, 0o755)
    events.append_event("mood", {"mood": "ok"}, str(d / "e.jsonl"))
    assert stat.S_IMODE(os.stat(d).st_mode) == 0o755


APPENDER = textwrap.dedent("""
    import sys
    sys.path.insert(0, {src!r})
    from prompt_goblin import events
    for i in range({n}):
        events.append_event("command", {{"name": "p" + sys.argv[1], "exit_code": 0, "duration_ms": i}})
""")


def _spawn(path, tag, n, tmp_path):
    env = dict(os.environ, USELESS_FRIENDS_EVENTS=str(path))
    return subprocess.Popen([sys.executable, "-c", APPENDER.format(src=SRC, n=n), tag], env=env)


def test_parallel_appenders(tmp_path):
    p = tmp_path / "par.jsonl"
    procs = [_spawn(p, str(k), 500, tmp_path) for k in range(2)]
    for pr in procs:
        assert pr.wait() == 0
    lines = p.read_bytes().split(b"\n")
    assert lines[-1] == b""
    parsed = [json.loads(x) for x in lines[:-1]]
    assert len(parsed) == 1000


def _big(path, n, pad=400):
    with open(path, "wb") as f:
        for i in range(n):
            f.write(events.make_line("command", {"name": "n%d" % i, "exit_code": 0, "duration_ms": i,
                                                 "pad": "x" * pad}))


def test_trim_keeps_last_2000(tmp_path):
    p = tmp_path / "t.jsonl"
    _big(p, 3000, pad=300)
    assert os.path.getsize(p) > events.TRIM_AT_BYTES
    assert events.maybe_trim(str(p)) is True
    lines = p.read_bytes().splitlines()
    assert len(lines) == 2000
    assert json.loads(lines[0])["data"]["name"] == "n1000"
    assert json.loads(lines[-1])["data"]["name"] == "n2999"
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert events.maybe_trim(str(p)) is False  # small now


def test_small_file_not_trimmed(tmp_path):
    p = tmp_path / "s.jsonl"
    events.append_event("mood", {"mood": "ok"}, str(p))
    assert events.maybe_trim(str(p)) is False


def test_trim_skipped_when_lock_busy(tmp_path):
    p = tmp_path / "b.jsonl"
    _big(p, 3000)
    code = ("import fcntl,os,sys,time\n"
            "fd=os.open(sys.argv[1]+'.lock',os.O_WRONLY|os.O_CREAT,0o600)\n"
            "fcntl.flock(fd,fcntl.LOCK_EX)\n"
            "print('locked',flush=True)\n"
            "sys.stdin.readline()\n")
    h = subprocess.Popen([sys.executable, "-c", code, str(p)], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, universal_newlines=True)
    try:
        assert h.stdout.readline().strip() == "locked"
        assert events.maybe_trim(str(p)) is False
        assert len(p.read_bytes().splitlines()) == 3000
    finally:
        h.stdin.write("\n")
        h.stdin.flush()
        h.wait()
    assert events.maybe_trim(str(p)) is True


def test_trim_while_appenders_run(tmp_path):
    p = tmp_path / "w.jsonl"
    _big(p, 3000)
    procs = [_spawn(p, str(k), 400, tmp_path) for k in range(2)]
    trimmed = 0
    for _ in range(5):
        trimmed += events.maybe_trim(str(p))
    for pr in procs:
        assert pr.wait() == 0
    assert trimmed >= 1
    lines = p.read_bytes().split(b"\n")
    assert lines[-1] == b""
    for x in lines[:-1]:
        json.loads(x)


def test_read_recent_filters(tmp_path):
    p = tmp_path / "r.jsonl"
    good1 = events.make_line("mood", {"mood": "panic"})
    good2 = events.make_line("command", {"name": "ls", "exit_code": 0, "duration_ms": 1})
    v2 = json.dumps({"v": 2, "ts": "t", "source": "prompt-goblin", "event": "mood", "data": {}}).encode()
    foreign = json.dumps({"v": 1, "ts": "t", "source": "commit-garden", "event": "garden",
                          "data": {"stage": 1, "health": 1}}).encode()
    unknown = json.dumps({"v": 1, "ts": "t", "source": "prompt-goblin", "event": "zzz", "data": {}}).encode()
    p.write_bytes(good1 + b"{not json\n" + v2 + b"\n" + foreign + b"\n" + unknown + b"\n\n" + good2)
    r = events.read_recent(10, str(p))
    assert [e["event"] for e in r] == ["mood", "command"]
    assert [e["event"] for e in events.read_recent(1, str(p))] == ["command"]


def test_read_recent_missing_file(tmp_path):
    assert events.read_recent(5, str(tmp_path / "nope")) == []


def test_read_recent_tail_only(tmp_path):
    p = tmp_path / "tail.jsonl"
    _big(p, 400)
    r = events.read_recent(3, str(p))
    assert [e["data"]["name"] for e in r] == ["n397", "n398", "n399"]


def test_append_failure_returns_false(tmp_path):
    f = tmp_path / "file"
    f.write_text("x")
    assert events.append_event("mood", {"mood": "ok"}, str(f / "sub" / "e.jsonl")) is False
