"""Round 8 end-to-end tests (T19): the REAL goblin CLI in isolated pty zsh and bash sessions.

Config refresh in record/init, `events = false`, `log_commit_messages = false`, `goblin doctor`
(hook checks, loose modes, temp-dir timing) and `goblin status`. Everything lives in a temp
HOME/ZDOTDIR/XDG/cwd with GIT_CEILING_DIRECTORIES; live sleep is off via a user TMOUT.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

import pexpect
import pytest

from shellpty import Session

REAL = Path(sys.executable).parent / "goblin"
assert REAL.exists(), "goblin console script missing next to %s" % sys.executable

SHELLS = [pytest.param("zsh", marks=pytest.mark.skipif(shutil.which("zsh") is None, reason="no zsh")), "bash"]
GIT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}


def cfg_path(tmp):
    return Path(tmp) / "config" / "prompt-goblin" / "config.toml"


def write_cfg(tmp, text):
    p = cfg_path(tmp)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    time.sleep(0.05)  # distinct mtime for the cache stamp


def mk(tmp, shell):
    tmp = Path(tmp)
    (tmp / "bin").mkdir(parents=True, exist_ok=True)
    (tmp / "bin" / "goblin").symlink_to(REAL)
    exports = "".join("export %s=%s\n" % kv for kv in GIT.items())
    if shell == "zsh":
        rc = "TMOUT=3600\n" + exports + 'eval "$(goblin init zsh)"\n'
    else:
        rc = exports + 'eval "$(goblin init bash)"\n'
    env_extra = {"PATH": "%s:/usr/bin:/bin:/usr/sbin:/sbin" % (tmp / "bin"), "SHELL": "/bin/" + shell}
    s = Session(tmp, shell=shell, hook=False, with_stub=False, rc_extra=rc, env_extra=env_extra)
    return s


def R(s, line):
    out = s.run(line)
    try:
        s.child.expect_exact("\0never\0", timeout=0.4)
    except (pexpect.TIMEOUT, pexpect.EOF):
        out += s.child.before or ""
    return out


def RR(s, cmd):
    """Run `cmd; echo DONE_<rc>` and return everything up to the DONE marker (immune to prompt redraws)."""
    s.child.sendline(cmd + "; echo DONE_$((40+2))_$?")
    s.child.expect(r"DONE_42_(\d+)\r?\n", timeout=30)
    out = s.child.before
    rc = int(s.child.match.group(1))
    s.wait_prompt()
    return out, rc


def events(tmp):
    f = Path(tmp) / "events.jsonl"
    if not f.exists():
        return []
    return [json.loads(l) for l in f.read_text().splitlines() if l.strip()]


def wait_for(pred, secs=8.0):
    end = time.time() + secs
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.1)
    return False


def names(tmp):
    return [e["data"].get("name") for e in events(tmp) if e["event"] == "command"]


def sdir(tmp):
    return Path(tmp) / "state" / "prompt-goblin"


def doctor_lines(out):
    d = {}
    for l in out.replace("\r", "").splitlines():
        m = re.match(r"^(ok|warn|fail)\s+(\S+)\s+(.*)$", l)
        if m:
            d[m.group(2)] = (m.group(1), m.group(3))
    return d


def snap(root):
    root = Path(root)
    out = {}
    if root.is_file():
        st = root.stat()
        return {str(root): (st.st_mtime_ns, st.st_size, stat.S_IMODE(st.st_mode), root.read_bytes())}
    if root.exists():
        for p in sorted(root.rglob("*")):
            st = p.stat()
            out[str(p)] = (st.st_mtime_ns, st.st_size, stat.S_IMODE(st.st_mode),
                           p.read_bytes() if p.is_file() else None)
    return out


@pytest.fixture(autouse=True)
def _real_home_untouched():
    home = Path.home()
    paths = [home / ".local/state/prompt-goblin", home / ".local/share/useless-friends",
             home / ".config/prompt-goblin"]
    before = [p.exists() for p in paths]
    yield
    assert [p.exists() for p in paths] == before, "real home was touched"


# ---------------------------------------------------------------- config edited while the shell is open
@pytest.mark.parametrize("shell", SHELLS)
def test_events_false_then_true_while_shell_open(tmp_path, shell):
    with mk(tmp_path, shell) as s:
        R(s, "echo one_a")
        assert wait_for(lambda: "echo" in names(tmp_path))
        n0 = len(events(tmp_path))
        write_cfg(tmp_path, "events = false\n")
        R(s, "echo two_b")          # this record call refreshes the cache and sees events = false
        R(s, "echo three_c")
        time.sleep(0.8)
        assert len(events(tmp_path)) == n0, events(tmp_path)
        write_cfg(tmp_path, "events = true\n# back on\n")
        R(s, "echo four_d")
        assert wait_for(lambda: len(events(tmp_path)) > n0)
        assert names(tmp_path)[-1] == "echo"


@pytest.mark.parametrize("shell", SHELLS)
def test_log_commit_messages_false_e2e(tmp_path, shell):
    with mk(tmp_path, shell) as s:
        R(s, "git init -q .")
        R(s, "git commit -q --allow-empty -m visible-msg")
        assert wait_for(lambda: any(e["event"] == "commit" for e in events(tmp_path)))
        first = [e for e in events(tmp_path) if e["event"] == "commit"][-1]
        assert first["data"].get("message") == "visible-msg", first
        write_cfg(tmp_path, "log_commit_messages = false\n")
        R(s, "echo tick")           # refresh happens on this record call (or the next)
        R(s, "git commit -q --allow-empty -m secret-msg")
        assert wait_for(lambda: len([e for e in events(tmp_path) if e["event"] == "commit"]) >= 2)
        second = [e for e in events(tmp_path) if e["event"] == "commit"][-1]
        assert second["data"].get("message") is None, second
        assert "secret-msg" not in (tmp_path / "events.jsonl").read_text()


@pytest.mark.parametrize("shell", SHELLS)
def test_idle_minutes_change_followed_in_cache_and_doctor(tmp_path, shell):
    write_cfg(tmp_path, "idle_minutes = 5\n")
    with mk(tmp_path, shell) as s:
        R(s, "echo a")
        cache = sdir(tmp_path) / "config.cache.json"
        assert wait_for(cache.exists)
        assert json.loads(cache.read_text())["idle_minutes"] == 5
        assert "baked idle 300s" in doctor_lines(R(s, "goblin doctor"))["tmout"][1]
        write_cfg(tmp_path, "idle_minutes = 7\n")
        R(s, "echo b")
        assert wait_for(lambda: json.loads(cache.read_text())["idle_minutes"] == 7)
        assert "baked idle 420s" in doctor_lines(R(s, "goblin doctor"))["tmout"][1]
        # a fresh `init` bakes the new value too (first line of the init output)
        r = subprocess.run([str(REAL), "init", shell], capture_output=True, text=True, cwd=str(tmp_path),
                           env={"HOME": str(tmp_path / "home"), "PATH": "/usr/bin:/bin",
                                "XDG_STATE_HOME": str(tmp_path / "state"),
                                "XDG_CONFIG_HOME": str(tmp_path / "config"),
                                "XDG_DATA_HOME": str(tmp_path / "data"),
                                "USELESS_FRIENDS_EVENTS": str(tmp_path / "events.jsonl"),
                                "GIT_CEILING_DIRECTORIES": str(tmp_path)})
        assert r.stdout.splitlines()[0] == "__GOBLIN_IDLE_S=420", r.stdout[:80]


# ---------------------------------------------------------------- doctor
@pytest.mark.parametrize("shell", SHELLS)
def test_doctor_inside_hook(tmp_path, shell):
    with mk(tmp_path, shell) as s:
        R(s, "echo warm")
        out, rc = RR(s, "goblin doctor")
        d = doctor_lines(out)
        assert rc == 0
        assert d["hook"][0] == "ok" and d["hook-shell"] == ("ok", shell), d
        assert "hook shell " + shell in d["shell"][1]
        assert d["timing"][0] in ("ok", "warn") and "p50" in d["timing"][1]
        assert ("bash-preexec" in d) == (shell == "bash")
        for k in ("state-dir", "state-files", "events-file", "config", "python"):
            assert k in d, d
        assert not any(v[0] == "fail" for v in d.values()), d


@pytest.mark.parametrize("shell", SHELLS)
def test_doctor_outside_hook_fails_line_exit_0(tmp_path, shell):
    env = {"HOME": str(tmp_path / "home"), "PATH": "/usr/bin:/bin", "SHELL": "/bin/" + shell,
           "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_CONFIG_HOME": str(tmp_path / "config"),
           "XDG_DATA_HOME": str(tmp_path / "data"), "USELESS_FRIENDS_EVENTS": str(tmp_path / "events.jsonl"),
           "GIT_CEILING_DIRECTORIES": str(tmp_path)}
    (tmp_path / "home").mkdir()
    r = subprocess.run([str(REAL), "doctor"], env=env, capture_output=True, text=True, cwd=str(tmp_path))
    assert r.returncode == 0 and r.stderr == ""
    d = doctor_lines(r.stdout)
    assert d["hook"][0] == "fail" and d["hook-shell"][0] == "fail", r.stdout


@pytest.mark.parametrize("shell", SHELLS)
def test_doctor_warns_on_loose_modes_and_changes_nothing(tmp_path, shell):
    with mk(tmp_path, shell) as s:
        R(s, "echo warm")
        log = tmp_path / "events.jsonl"
        assert wait_for(log.exists)
        time.sleep(0.8)  # background record of the previous command is done
        sd = sdir(tmp_path)
        sd.chmod(0o755)
        log.chmod(0o644)
        # (1) doctor inside the live shell warns. The shell's own background `record` for this very
        # command may later re-tighten the log (append_event fchmods 0600): that is the writer, not doctor.
        out, rc = RR(s, "goblin doctor")
        d = doctor_lines(out)
        assert rc == 0
        assert d["state-dir"][0] == "warn" and "0755" in d["state-dir"][1], d
        assert d["events-file"][0] == "warn" and "0644" in d["events-file"][1], d
        assert stat.S_IMODE(sd.stat().st_mode) == 0o755  # no writer touches the state dir mode
        time.sleep(0.8)
        # (2) doctor alone (no shell writer): nothing changes, byte for byte and mode for mode
        log.chmod(0o644)
        env = {"HOME": str(tmp_path / "home"), "PATH": "/usr/bin:/bin", "GOBLIN_HOOK": "1", "GOBLIN_HOOK_SHELL": shell,
               "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_CONFIG_HOME": str(tmp_path / "config"),
               "XDG_DATA_HOME": str(tmp_path / "data"), "USELESS_FRIENDS_EVENTS": str(log),
               "GIT_CEILING_DIRECTORIES": str(tmp_path)}
        sd.chmod(0o755)
        before = (snap(sd), snap(log))
        r = subprocess.run([str(REAL), "doctor"], env=env, capture_output=True, text=True, cwd=str(tmp_path))
        assert r.returncode == 0
        d = doctor_lines(r.stdout)
        assert d["state-dir"][0] == "warn" and d["events-file"][0] == "warn", r.stdout
        assert (snap(sd), snap(log)) == before
        assert stat.S_IMODE(sd.stat().st_mode) == 0o755 and stat.S_IMODE(log.stat().st_mode) == 0o644


@pytest.mark.parametrize("shell", SHELLS)
def test_doctor_timing_does_not_touch_session_state(tmp_path, shell):
    with mk(tmp_path, shell) as s:
        R(s, "echo warm")
        time.sleep(0.8)  # let background record settle
        watch = [sdir(tmp_path), tmp_path / "events.jsonl", tmp_path / "data", tmp_path / "config"]
        # take the snapshot in a command that itself does not write (doctor is the only thing run next)
        before = [snap(p) for p in watch]
        r = subprocess.run([str(REAL), "doctor"], capture_output=True, text=True, cwd=str(tmp_path),
                           env={"HOME": str(tmp_path / "home"), "PATH": "/usr/bin:/bin",
                                "GOBLIN_HOOK": "1", "GOBLIN_HOOK_SHELL": shell,
                                "XDG_STATE_HOME": str(tmp_path / "state"),
                                "XDG_CONFIG_HOME": str(tmp_path / "config"),
                                "XDG_DATA_HOME": str(tmp_path / "data"),
                                "USELESS_FRIENDS_EVENTS": str(tmp_path / "events.jsonl"),
                                "GIT_CEILING_DIRECTORIES": str(tmp_path)})
        assert r.returncode == 0 and "timing" in r.stdout, r.stdout
        after = [snap(p) for p in watch]
        assert before == after


# ---------------------------------------------------------------- status
@pytest.mark.parametrize("shell", SHELLS)
def test_status_after_commands(tmp_path, shell):
    with mk(tmp_path, shell) as s:
        R(s, "false")
        R(s, "echo hello_status")
        assert wait_for(lambda: "echo" in names(tmp_path))
        out, rc = RR(s, "goblin status")
        out = out.replace("\r", "")
        assert rc == 0
        assert re.search(r"^mood\s+\S+", out, re.M), out
        assert "counters" in out and "last events" in out
        assert '"name":"echo"' in out and "command" in out
        assert "exit_code\":1" in out, out
        for p in ("events    ", "config    ", "state     "):
            assert p in out


def test_status_with_no_files_exits_0(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "XDG_STATE_HOME": str(tmp_path / "state"),
           "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_DATA_HOME": str(tmp_path / "data"),
           "USELESS_FRIENDS_EVENTS": str(tmp_path / "events.jsonl"),
           "GIT_CEILING_DIRECTORIES": str(tmp_path)}
    r = subprocess.run([str(REAL), "status"], env=env, capture_output=True, text=True, cwd=str(tmp_path))
    assert r.returncode == 0 and r.stderr == ""
    assert "mood" in r.stdout and "last events: none" in r.stdout
    assert not (tmp_path / "state").exists() and not (tmp_path / "events.jsonl").exists(), "status must be read-only"
