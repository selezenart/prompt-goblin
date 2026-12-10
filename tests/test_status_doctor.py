"""T19: `goblin status` and `goblin doctor` (SOW 4, design status/doctor, 10). Real CLI, isolated env."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from shellpty import Session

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


def test_doctor_live_sleep_from_hook_variable(run):
    base = dict(GOBLIN_HOOK="1", GOBLIN_HOOK_SHELL="zsh")
    on = parse(run("doctor", GOBLIN_LIVE_SLEEP="on", **base).stdout)["tmout"]
    assert on[0] == "ok" and "baked idle 600s" in on[1]
    for reason in ("user-tmout", "user-trapalrm", "user-alrm-trap"):
        lvl, detail = parse(run("doctor", GOBLIN_LIVE_SLEEP="off:" + reason, **base).stdout)["tmout"]
        assert lvl == "warn" and "live sleep is off" in detail and "eval line last" in detail, reason
    lvl, detail = parse(run("doctor", GOBLIN_LIVE_SLEEP="off:state-dir", **base).stdout)["tmout"]
    assert lvl == "warn" and "state folder" in detail
    lvl, detail = parse(run("doctor", **base).stdout)["tmout"]
    assert lvl == "warn" and "hook not loaded" in detail


def test_doctor_bash_tmout_is_info_not_zsh_advice(run):
    lvl, detail = parse(run("doctor", GOBLIN_HOOK="1", GOBLIN_HOOK_SHELL="bash",
                            GOBLIN_LIVE_SLEEP="off:bash", TMOUT="30").stdout)["tmout"]
    assert lvl == "ok" and "auto-logout" in detail and "eval" not in detail and ".zshrc" not in detail


def test_status_strips_escape_sequences_from_log(run, tmp_path):
    bad = {"v": 1, "ts": "\x1b]0;pwned\x07T", "source": "prompt-goblin", "event": "mood", "data": {"mood": "ok"}}
    (tmp_path / "events.jsonl").write_text(json.dumps(bad) + "\n")
    r = run("status")
    assert r.returncode == 0 and "\x1b" not in r.stdout and "\x07" not in r.stdout and "mood" in r.stdout


# ---- real shells: the hook exports GOBLIN_LIVE_SLEEP and doctor reports from it

def _doctor_in(tmp, shell, rc_pre, hook=True, reload=False, between=""):
    (tmp / "bin").mkdir(parents=True, exist_ok=True)
    (tmp / "bin" / "goblin").symlink_to(REAL)
    ev = 'eval "$(goblin init %s)"\n' % shell
    rc = rc_pre + (ev if hook else "") + ((between + ev) if reload else "")
    env_extra = {"PATH": "%s:/usr/bin:/bin:/usr/sbin:/sbin" % (tmp / "bin"), "SHELL": "/bin/" + shell}
    with Session(tmp, shell=shell, hook=False, with_stub=False, rc_extra=rc, env_extra=env_extra) as s:
        s.child.sendline("goblin doctor | grep -E '^(ok|warn|fail) +(hook|tmout) '; echo DONE_$((40+2))")
        s.child.expect(r"DONE_42\r?\n", timeout=60)
        out = s.child.before
    return parse("\n".join(l.strip() for l in out.splitlines() if LINE.match(l.strip())))


@pytest.mark.skipif(shutil.which("zsh") is None, reason="no zsh")
def test_zsh_user_tmout_before_hook_warns_with_zsh_advice(tmp_path):
    rows = _doctor_in(tmp_path, "zsh", "TMOUT=3600\n")
    assert rows["hook"][0] == "ok"
    lvl, detail = rows["tmout"]
    assert lvl == "warn" and "TMOUT" in detail and "eval line last" in detail and "zsh" in detail


@pytest.mark.skipif(shutil.which("zsh") is None, reason="no zsh")
def test_zsh_without_user_tmout_live_sleep_on(tmp_path):
    rows = _doctor_in(tmp_path, "zsh", "")
    assert rows["tmout"][0] == "ok" and "live sleep on" in rows["tmout"][1]


@pytest.mark.skipif(shutil.which("zsh") is None, reason="no zsh")
def test_zsh_resourced_rc_still_on_and_no_remove_your_tmout_line(tmp_path):
    rows = _doctor_in(tmp_path, "zsh", "", reload=True)
    lvl, detail = rows["tmout"]
    assert lvl == "ok" and "live sleep on" in detail and "remove" not in detail


@pytest.mark.skipif(shutil.which("zsh") is None, reason="no zsh")
def test_zsh_user_tmout_between_loads_warns(tmp_path):
    rows = _doctor_in(tmp_path, "zsh", "", reload=True, between="TMOUT=3600\n")
    assert rows["tmout"][0] == "warn" and "TMOUT" in rows["tmout"][1]


def test_doctor_probe_failed_reason_is_mapped(run):
    lvl, detail = parse(run("doctor", GOBLIN_HOOK="1", GOBLIN_HOOK_SHELL="zsh",
                            GOBLIN_LIVE_SLEEP="off:probe-failed").stdout)["tmout"]
    assert lvl == "warn" and "probe" in detail and "reason" not in detail


def test_bash_with_tmout_is_info_line_only(tmp_path):
    rows = _doctor_in(tmp_path, "bash", "TMOUT=3600\n")
    lvl, detail = rows["tmout"]
    assert lvl == "ok" and "auto-logout" in detail and "eval line last" not in detail and "zsh-only" in detail


def test_no_hook_in_shell_reports_not_loaded(tmp_path):
    rows = _doctor_in(tmp_path, "bash", "", hook=False)
    assert rows["hook"][0] == "fail"
    assert rows["tmout"][0] == "warn" and "hook not loaded" in rows["tmout"][1]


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
