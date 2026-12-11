"""Acceptance tests AC7 (self-healing files) and AC8 (no command text in any process list), REAL goblin CLI.

AC7: run a few prompts, delete state.json, config.cache.json and events.jsonl, run again: nothing on
stderr, all three files are back, and the event log is mode 0600.

AC8: an interactive pty shell runs `sh -c 'sleep 3; :' s3cr3t-arg` (plain `sleep 3 s3cr3t-arg` is an error on macOS, so the word is sh's $0; same ps visibility) while a thread samples `ps -eo args` every 50 ms
(during and after). No line that mentions goblin may contain the secret word. Without a live goblin
process this test could not fail ("no goblin process is alive during sleep 3"), so goblin is put on
PATH as a slow wrapper (`sh` script that sleeps 0.6 s, then execs the real CLI). Its ps line is
"/bin/sh <tmp>/bin/goblin <args>", so every argv the hook passes is visible to the sampler, and the
test asserts that the sampler saw such lines (and the secret-bearing `sleep` line itself, to prove the
sampler can see the word at all). Failure was shown by putting the word on goblin's argv.

Rules kept: CLI from sys.executable's bin dir (missing = failure); HOME, ZDOTDIR, XDG_*, cwd and the
event log live in tmp_path; git cannot climb out of it. Bash runs also against /bin/bash when it is a
different file; GOBLIN_TEST_BASH (if set) replaces the PATH bash and is the only bash run.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from shellpty import Session

PY = Path(sys.executable)
REAL = PY.parent / "goblin"
assert REAL.exists(), "goblin console script missing next to %s: run `pip install -e .`" % sys.executable

SECRET = "s3cr3t-arg"

_SHELLS = [pytest.param("zsh", None, id="zsh",
                        marks=pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not installed")),
           pytest.param("bash", None, id="bash")]
if not os.environ.get("GOBLIN_TEST_BASH") and Path("/bin/bash").exists() \
        and os.path.realpath("/bin/bash") != os.path.realpath(shutil.which("bash") or ""):
    _SHELLS.append(pytest.param("bash", "/bin/bash", id="bash-/bin/bash"))
SHELLS = pytest.mark.parametrize("shell,bashbin", _SHELLS)


def iso_env(tmp: Path) -> dict:
    (tmp / "home").mkdir(parents=True, exist_ok=True)
    return {"HOME": str(tmp / "home"), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "en_US.UTF-8",
            "XDG_STATE_HOME": str(tmp / "state"), "XDG_CONFIG_HOME": str(tmp / "config"),
            "XDG_DATA_HOME": str(tmp / "data"), "USELESS_FRIENDS_EVENTS": str(tmp / "events.jsonl"),
            "GIT_CEILING_DIRECTORIES": str(tmp), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}


# ---------------------------------------------------------------- AC7
def _cli(tmp, *args, env=None):
    work = tmp / "work"
    work.mkdir(exist_ok=True)
    return subprocess.run([str(REAL), *args], env=env or iso_env(tmp), cwd=str(work),
                          capture_output=True, text=True, timeout=30)


def _run_session(tmp):
    """A few prompts and recorded commands, like a shell would do."""
    for code in ("0", "1", "0"):
        r = _cli(tmp, "prompt", "--shell=zsh", "--exit=" + code)
        assert r.returncode == 0 and r.stderr == "", r.stderr
    r = _cli(tmp, "record", "--shell=zsh", "--exit=1", "--w1=false")
    assert r.stderr == "", r.stderr
    r = _cli(tmp, "prompt", "--shell=zsh", "--exit=0")
    assert r.returncode == 0 and r.stderr == "", r.stderr


def test_ac7_delete_state_cache_and_log_then_run_again(tmp_path):
    tmp = tmp_path
    _run_session(tmp)
    # init bakes the config cache; make sure it exists before we delete it
    r = _cli(tmp, "init", "zsh")
    assert r.returncode == 0 and r.stderr == "", r.stderr
    state = list((tmp / "state").rglob("state.json"))
    cache = list((tmp / "state").rglob("config.cache.json"))
    log = tmp / "events.jsonl"
    assert state and cache and log.exists(), (state, cache, log.exists())
    for p in (state[0], cache[0], log):
        p.unlink()

    _run_session(tmp)
    r = _cli(tmp, "init", "zsh")
    assert r.returncode == 0 and r.stderr == "", r.stderr
    time.sleep(0.5)  # a background record may still be writing
    assert state[0].exists(), "state.json not recreated"
    assert cache[0].exists(), "config.cache.json not recreated"
    assert log.exists(), "events.jsonl not recreated"
    assert stat.S_IMODE(log.stat().st_mode) == 0o600, oct(log.stat().st_mode)


# ---------------------------------------------------------------- AC8
class PsSampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.stop = threading.Event()
        self.lines = set()

    def run(self):
        while not self.stop.is_set():
            out = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout
            self.lines.update(out.splitlines())
            self.stop.wait(0.05)


def install_slow_wrapper(tmp: Path, real: Path) -> Path:
    b = tmp / "bin"
    b.mkdir(parents=True, exist_ok=True)
    dst = b / "goblin"
    dst.write_text('#!/bin/sh\nsleep 0.6\nexec "%s" "$@"\n' % real)
    dst.chmod(dst.stat().st_mode | stat.S_IXUSR)
    return b


def _shell(tmp, shell, bashbin, monkeypatch):
    bindir = install_slow_wrapper(tmp, REAL)
    path = "%s:/usr/bin:/bin:/usr/sbin:/sbin" % bindir
    rc = 'eval "$(goblin init %s)"\n' % shell
    if shell == "bash":
        if bashbin:
            monkeypatch.setenv("GOBLIN_TEST_BASH", bashbin)
    return Session(tmp, shell=shell, hook=False, with_stub=False, rc_extra=rc, env_extra={"PATH": path},
                   timeout=30)


@SHELLS
def test_ac8_secret_word_never_in_goblin_process_list(tmp_path, shell, bashbin, monkeypatch):
    sampler = PsSampler()
    with _shell(tmp_path, shell, bashbin, monkeypatch) as s:
        sampler.start()
        try:
            s.child.sendline("sh -c 'sleep 3; :' %s" % SECRET)
            time.sleep(1.0)
            s.wait_prompt()
            s.run("true")
            time.sleep(1.5)  # background record + wrapper delay finish after the prompt
        finally:
            sampler.stop.set()
            sampler.join(5)
    lines = sampler.lines
    goblin = [l for l in lines if "goblin" in l and str(tmp_path) in l]
    # the sampler must have seen goblin running, else this test could not fail
    assert any(" record " in l or " prompt " in l for l in goblin), "sampler never saw a goblin process: %r" % goblin[:5]
    # ... and it can see the secret word itself (the user's own sleep)
    assert any(SECRET in l and "goblin" not in l for l in lines), "sampler missed the long command line"
    leaked = [l for l in lines if "goblin" in l and "s3cr3t" in l]
    assert not leaked, leaked
