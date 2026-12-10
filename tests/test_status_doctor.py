"""T19: `goblin status` and `goblin doctor` (SOW 4, design status/doctor, 10). Real CLI, isolated env."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REAL = Path(sys.executable).parent / "goblin"
assert REAL.exists(), "goblin console script missing next to %s: run `pip install -e .`" % sys.executable

LINE = re.compile(r"^(ok|warn|fail)\s{2,}(\S+)\s{2}(.*)$")
CHECKS = ["hook", "hook-shell", "state-dir", "state-files", "events-file", "config", "python", "shell",
          "tmout", "timing"]


@pytest.fixture
def run(tmp_path):
    cwd = tmp_path / "cwd"
    cwd.mkdir()

    def _run(*args, **extra):
        env = {k: v for k, v in os.environ.items()
               if k not in ("GOBLIN_HOOK", "GOBLIN_HOOK_SHELL", "GOBLIN_DEBUG", "TMOUT")}
        env.update(extra)
        return subprocess.run([str(REAL), *args], capture_output=True, text=True, env=env, cwd=str(cwd),
                              stdin=subprocess.DEVNULL, timeout=120)
    return _run


def parse(out):
    rows = {}
    for line in out.splitlines():
        m = LINE.match(line)
        assert m, "bad doctor line: %r" % line
        rows[m.group(2)] = (m.group(1), m.group(3))
    return rows


def test_status_with_no_files_at_all(run):
    r = run("status")
    assert r.returncode == 0 and r.stderr == ""
    assert re.search(r"^mood\s+ok", r.stdout, re.M)
    assert "last events: none" in r.stdout
    for label in ("events", "config", "state"):
        assert re.search(r"^%s\s+/" % label, r.stdout, re.M), label


def test_status_shows_last_five_events_and_paths(run, tmp_path):
    log = tmp_path / "events.jsonl"
    for i in range(7):
        subprocess.run([str(REAL), "record", "--exit=%d" % i, "--w1=cmd%d" % i, "--duration=1"],
                       env=dict(os.environ), cwd=str(tmp_path), check=True, stdin=subprocess.DEVNULL)
    assert len(log.read_text().splitlines()) == 7
    r = run("status")
    assert r.returncode == 0 and r.stderr == ""
    assert "cmd0" not in r.stdout and "cmd1" not in r.stdout
    assert all("cmd%d" % i in r.stdout for i in range(2, 7))
    assert str(log) in r.stdout
    assert str(tmp_path / "config" / "prompt-goblin" / "config.toml") in r.stdout
    assert str(tmp_path / "state" / "prompt-goblin" / "state.json") in r.stdout


def test_status_survives_garbage_files(run, tmp_path):
    (tmp_path / "state" / "prompt-goblin").mkdir(parents=True)
    (tmp_path / "state" / "prompt-goblin" / "state.json").write_text("{nope")
    (tmp_path / "events.jsonl").write_bytes(b"garbage\n\x00\xff\n")
    r = run("status")
    assert r.returncode == 0 and r.stderr == ""


def test_doctor_has_every_check_and_exits_0(run):
    r = run("doctor", GOBLIN_HOOK="1", GOBLIN_HOOK_SHELL="zsh")
    assert r.returncode == 0 and r.stderr == ""
    rows = parse(r.stdout)
    for name in CHECKS:
        assert name in rows, name
    assert rows["hook"][0] == "ok" and rows["hook-shell"][0] == "ok"
    assert "bash-preexec" not in rows
    assert re.search(r"p50 \d+ ms, p95 \d+ ms over 20 runs", rows["timing"][1])


def test_doctor_bash_shows_preexec_version(run):
    rows = parse(run("doctor", GOBLIN_HOOK="1", GOBLIN_HOOK_SHELL="bash").stdout)
    assert rows["bash-preexec"][0] == "ok" and re.search(r"\d+\.\d+\.\d+", rows["bash-preexec"][1])


def test_doctor_no_hook_env_is_fail(run):
    r = run("doctor")
    assert r.returncode == 0
    rows = parse(r.stdout)
    assert rows["hook"][0] == "fail" and rows["hook-shell"][0] == "fail"


def test_doctor_with_no_files_works_and_creates_nothing(run, tmp_path):
    r = run("doctor", GOBLIN_HOOK="1", GOBLIN_HOOK_SHELL="zsh")
    assert r.returncode == 0 and r.stderr == ""
    rows = parse(r.stdout)
    assert rows["state-dir"][0] == "ok" and rows["events-file"][0] == "ok"
    assert not (tmp_path / "state").exists() and not (tmp_path / "config").exists()
    assert not (tmp_path / "events.jsonl").exists() and not (tmp_path / "data").exists()


def test_doctor_loose_modes_warn_and_are_not_fixed(run, tmp_path):
    sd = tmp_path / "state" / "prompt-goblin"
    sd.mkdir(parents=True)
    sd.chmod(0o755)
    (sd / "state.json").write_text("{}")
    (sd / "state.json").chmod(0o644)
    log = tmp_path / "events.jsonl"
    log.write_text("")
    log.chmod(0o644)
    rows = parse(run("doctor", GOBLIN_HOOK="1", GOBLIN_HOOK_SHELL="zsh").stdout)
    assert rows["state-dir"][0] == "warn" and "0755" in rows["state-dir"][1]
    assert rows["state-files"][0] == "warn" and "0644" in rows["state-files"][1]
    assert rows["events-file"][0] == "warn"
    assert (sd.stat().st_mode & 0o777) == 0o755 and ((sd / "state.json").stat().st_mode & 0o777) == 0o644
    assert (log.stat().st_mode & 0o777) == 0o644


def test_doctor_bad_config_warns(run, tmp_path):
    cfg = tmp_path / "config" / "prompt-goblin"
    cfg.mkdir(parents=True)
    (cfg / "config.toml").write_text("this is [not toml\n")
    rows = parse(run("doctor", GOBLIN_HOOK="1", GOBLIN_HOOK_SHELL="zsh").stdout)
    assert rows["config"][0] == "warn"


def test_doctor_tmout_mismatch_warns(run):
    rows = parse(run("doctor", GOBLIN_HOOK="1", GOBLIN_HOOK_SHELL="zsh", TMOUT="7").stdout)
    assert rows["tmout"][0] == "warn"
    rows = parse(run("doctor", GOBLIN_HOOK="1", GOBLIN_HOOK_SHELL="zsh", TMOUT="600").stdout)
    assert rows["tmout"][0] == "ok"


def test_doctor_timing_leaves_real_state_alone_and_prints_no_secrets(run, tmp_path):
    secret = "s3cr3t-commit-msg"
    (tmp_path / "events.jsonl").write_text(
        json.dumps({"v": 1, "ts": "2026-01-01T00:00:00+00:00", "source": "prompt-goblin", "event": "commit",
                    "data": {"repo": "r", "branch": "b", "hash": "abc1234", "message": secret}}) + "\n")
    sd = tmp_path / "state" / "prompt-goblin"
    sd.mkdir(parents=True)
    (sd / "state.json").write_text('{"v":1,"mood":"happy"}\n')
    snap = lambda: sorted((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in tmp_path.rglob("*")
                          if p.name != "cwd")
    before = snap()
    r = run("doctor", GOBLIN_HOOK="1", GOBLIN_HOOK_SHELL="zsh")
    assert secret not in r.stdout and secret not in r.stderr
    assert snap() == before, "doctor must not touch the real dirs"
    assert re.search(r"p95 \d+ ms", r.stdout)
