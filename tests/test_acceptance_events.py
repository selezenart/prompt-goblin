"""T15 acceptance (SOW AC3, AC4, AC6, AC7): the REAL goblin CLI in isolated pty shells (zsh, bash).

Everything lives in a temp HOME/ZDOTDIR/XDG/cwd; git cannot walk out of it. Live sleep is off
(zsh: a user TMOUT). Every wait is a tolerant poll that is asserted; no exact sleeps decide a test.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import time
from pathlib import Path

import pexpect
import pytest

from goblin_bin import GOBLIN, bash_bins
from shellpty import Session
from test_record import validate_line

ROOT = Path(__file__).resolve().parent.parent
REAL = GOBLIN

PANIC, LOVE, SAD = "(O _ O)!", "(^ 3 ^)~", "(; _ ;)"
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
needs_zsh = pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not installed")

_bash_bins = bash_bins()
BASHES = pytest.mark.parametrize("bashbin", _bash_bins, ids=lambda b: b or "path-bash")


# ---------------------------------------------------------------- helpers
def prepare(tmp: Path) -> None:
    b = tmp / "bin"
    b.mkdir(parents=True, exist_ok=True)
    (b / "goblin").symlink_to(REAL)
    n = b / "norminette"
    n.write_text("#!/bin/sh\nexit 1\n")
    n.chmod(n.stat().st_mode | stat.S_IXUSR)


def make_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    for a in (["init", "-q", "-b", "main"], ["config", "user.name", "Gob Lin"],
              ["config", "user.email", "gob@example.invalid"], ["config", "commit.gpgsign", "false"]):
        subprocess.run(["git", *a], cwd=str(path), check=True, capture_output=True,
                       env={"PATH": "/usr/bin:/bin", "HOME": str(path), "GIT_CONFIG_GLOBAL": os.devnull,
                            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CEILING_DIRECTORIES": str(path.parent)})


def mk(tmp, shell, monkeypatch, bashbin=None, tag="", cwd=None, rc_before="", env_extra=None):
    """Real-CLI interactive session in tmp/<tag>; a probe appends '<exit>|<plain segment>' per prompt."""
    tmp = Path(tmp)
    probe = tmp / ("probe%s.log" % tag)
    if shell == "zsh":
        rc = ("TMOUT=3600\n" + rc_before + '\neval "$(goblin init zsh)"\n'
              '__probe() { print -r -- "$?|$GOBLIN_SEGMENT_PLAIN" >> "%s"; }\n'
              "autoload -Uz add-zsh-hook; add-zsh-hook precmd __probe\n" % probe)
        if cwd:
            rc += 'cd "%s"\n' % cwd
    else:
        rc = (rc_before + '\nPROMPT_COMMAND="${PROMPT_COMMAND:+$PROMPT_COMMAND;}"\'echo "$?|$GOBLIN_SEGMENT_PLAIN" >> "%s"\'\n'
              % probe + 'eval "$(goblin init bash)"\n')
        if cwd:
            rc += 'cd "%s"\n' % cwd
    env = {"PATH": "%s:/usr/bin:/bin:/usr/sbin:/sbin" % (tmp / "bin")}
    env.update(env_extra or {})
    if bashbin:
        monkeypatch.setenv("GOBLIN_TEST_BASH", bashbin)
    sub = tmp / ("sh" + tag)
    sub.mkdir(exist_ok=True)
    # Session keeps its own files under `sub`, but shares the tmp-level HOME/XDG/event log via env.
    shared = dict(HOME=str(tmp / "home"), XDG_STATE_HOME=str(tmp / "state"), XDG_CONFIG_HOME=str(tmp / "config"),
                  XDG_DATA_HOME=str(tmp / "data"), USELESS_FRIENDS_EVENTS=str(tmp / "events.jsonl"),
                  GIT_CEILING_DIRECTORIES=str(tmp))
    shared.update(env)
    s = Session(sub, shell=shell, hook=False, with_stub=False, rc_extra=rc, env_extra=shared)
    s.probe = probe
    return s


def drain(s, secs=0.3):
    try:
        s.child.expect_exact("\0never\0", timeout=secs)
    except (pexpect.TIMEOUT, pexpect.EOF):
        pass


def R(s, line):
    out = s.run(line)
    try:
        s.child.expect_exact("\0never\0", timeout=0.4)
    except (pexpect.TIMEOUT, pexpect.EOF):
        out += s.child.before or ""
    return out


def wait_until(pred, secs=15.0, s=None):
    end = time.time() + secs
    while time.time() < end:
        if pred():
            return True
        drain(s, 0.1) if s is not None else time.sleep(0.1)
    return False


def events_of(tmp: Path):
    p = tmp / "events.jsonl"
    if not p.exists():
        return []
    return [validate_line(l + "\n") for l in p.read_text(encoding="utf-8").splitlines()]


def find(tmp, kind, pred=lambda d: True):
    return [o for o in events_of(tmp) if o["event"] == kind and pred(o["data"])]


def last_plain(s):
    f = s.probe
    return f.read_text().splitlines()[-1].split("|", 1)[1] if f.exists() and f.read_text().strip() else None


def shells():
    return [pytest.param("zsh", None, id="zsh", marks=needs_zsh)] + \
           [pytest.param("bash", b, id=("bash" if b is None else "bin-bash")) for b in _bash_bins]


SHELLS = pytest.mark.parametrize("shell,bashbin", shells())


# ---------------------------------------------------------------- AC3
@SHELLS
def test_ac3_norminette_panic_and_event(tmp_path, monkeypatch, shell, bashbin):
    prepare(tmp_path)
    with mk(tmp_path, shell, monkeypatch, bashbin) as s:
        R(s, "norminette")
        assert wait_until(lambda: (last_plain(s) or '').endswith(PANIC), 10, s), s.probe.read_text()
        assert wait_until(lambda: find(tmp_path, "norminette"), 15, s), events_of(tmp_path)
        assert find(tmp_path, "norminette")[0]["data"] == {"ok": False, "errors": None}
        assert find(tmp_path, "command", lambda d: d["name"] == "norminette" and d["exit_code"] == 1)
        assert wait_until(lambda: find(tmp_path, "mood", lambda d: d["mood"] == "panic"), 15, s)
        assert (tmp_path / "events.jsonl").stat().st_mode & 0o777 == 0o600


# ---------------------------------------------------------------- AC4 (+ unknown command)
@needs_git
@SHELLS
def test_ac4_commit_love_event_and_unknown_command_null(tmp_path, monkeypatch, shell, bashbin):
    prepare(tmp_path)
    repo = tmp_path / "libft"
    make_repo(repo)
    with mk(tmp_path, shell, monkeypatch, bashbin, cwd=repo) as s:
        R(s, "git commit -q --allow-empty -m x")
        assert wait_until(lambda: (last_plain(s) or '').endswith(LOVE), 10, s), s.probe.read_text()
        assert wait_until(lambda: find(tmp_path, "commit"), 15, s), events_of(tmp_path)
        c = find(tmp_path, "commit")[0]["data"]
        assert c["repo"] == "libft" and c["branch"] == "main" and c["message"] == "x"
        assert len(c["hash"]) >= 7
        assert find(tmp_path, "command", lambda d: d["name"] == "git" and d["exit_code"] == 0)
        assert wait_until(lambda: find(tmp_path, "mood", lambda d: d["mood"] == "love"), 15, s)
        R(s, "xq-no-such-cmd-s3cr3t arg")
        assert wait_until(lambda: find(tmp_path, "command", lambda d: d["exit_code"] == 127), 15, s)
        assert find(tmp_path, "command", lambda d: d["exit_code"] == 127)[0]["data"]["name"] is None
        time.sleep(0.5)
        assert "s3cr3t" not in (tmp_path / "events.jsonl").read_text()
        assert "xq-no-such" not in (tmp_path / "events.jsonl").read_text()


# ---------------------------------------------------------------- AC6
@needs_git
@SHELLS
def test_ac6_two_shells_commit_at_once(tmp_path, monkeypatch, shell, bashbin):
    """Smoke test: the shells overlap only incidentally and short O_APPEND writes rarely interleave, so this
    checks whole lines and counts. The real proof is the unit test test_events.py::test_parallel_appenders."""
    prepare(tmp_path)
    go = tmp_path / "go"
    n = 4
    repos = []
    shs = []
    try:
        for tag in ("a", "b"):
            r = tmp_path / ("repo" + tag)
            make_repo(r)
            repos.append(r)
            shs.append(mk(tmp_path, shell, monkeypatch, bashbin, tag=tag, cwd=r))
        for s in shs:
            # the barrier command holds both shells until the `go` file exists
            s.child.sendline('until [ -e "%s" ]; do sleep 0.02; done' % go)
        time.sleep(0.5)
        go.write_text("go")
        for s in shs:
            s.wait_prompt()
        for i in range(n):
            # compound commands are a known gap (first word only), so each commit is its own line,
            # sent to both shells back to back so the two commits overlap
            for s in shs:
                s.child.sendline("git commit -q --allow-empty -m c%d" % i)
            for s in shs:
                s.wait_prompt()
        want = 2 * n
        assert wait_until(lambda: len(find(tmp_path, "commit")) >= want, 40), len(find(tmp_path, "commit"))
        time.sleep(0.5)
        raw = (tmp_path / "events.jsonl").read_text(encoding="utf-8").splitlines()
        for l in raw:
            validate_line(l + "\n")                     # every line is whole and valid
        commits = find(tmp_path, "commit")
        assert len(commits) == want
        assert {c["data"]["repo"] for c in commits} == {"repoa", "repob"}
    finally:
        for s in shs:
            s.close()


# ---------------------------------------------------------------- AC7
@SHELLS
def test_ac7_deleted_log_is_recreated_0600(tmp_path, monkeypatch, shell, bashbin):
    prepare(tmp_path)
    uf = tmp_path / "uf"
    with mk(tmp_path, shell, monkeypatch, bashbin, env_extra={"USELESS_FRIENDS_EVENTS": str(uf / "events.jsonl")},
            rc_before="umask 000") as s:
        R(s, "true")
        log = uf / "events.jsonl"
        assert wait_until(lambda: log.exists() and log.read_text().strip(), 15, s)
        shutil.rmtree(str(uf))                           # log and its folder
        shutil.rmtree(str(tmp_path / "state"), ignore_errors=True)
        R(s, "false")
        assert wait_until(lambda: log.exists() and log.read_text().strip(), 15, s)
        assert log.stat().st_mode & 0o777 == 0o600
        assert uf.stat().st_mode & 0o777 == 0o700
        for l in log.read_text().splitlines():
            validate_line(l + "\n")
        assert wait_until(lambda: (last_plain(s) or '').endswith(SAD), 10, s)


# ---------------------------------------------------------------- privacy switches
def write_config(tmp_path, monkeypatch, **kw):
    from prompt_goblin import state
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    state.write_config_cache(dict(state.DEFAULT_CONFIG, **kw))


@needs_git
@SHELLS
def test_message_null_switch(tmp_path, monkeypatch, shell, bashbin):
    prepare(tmp_path)
    repo = tmp_path / "r"
    make_repo(repo)
    write_config(tmp_path, monkeypatch, log_commit_messages=False)
    with mk(tmp_path, shell, monkeypatch, bashbin, cwd=repo) as s:
        R(s, "git commit -q --allow-empty -m top-secret-subject")
        assert wait_until(lambda: find(tmp_path, "commit"), 15, s)
        assert find(tmp_path, "commit")[0]["data"]["message"] is None
        assert "top-secret-subject" not in (tmp_path / "events.jsonl").read_text()


@needs_git
@SHELLS
def test_events_false_writes_no_log(tmp_path, monkeypatch, shell, bashbin):
    """events=false: commands, a failure, norminette and a commit still change the face, but no log appears."""
    prepare(tmp_path)
    repo = tmp_path / "r"
    make_repo(repo)
    write_config(tmp_path, monkeypatch, events=False)
    with mk(tmp_path, shell, monkeypatch, bashbin, cwd=repo) as s:
        R(s, "false")
        assert wait_until(lambda: (last_plain(s) or '').endswith(SAD), 10, s)   # the session works
        R(s, "norminette")
        R(s, "git commit -q --allow-empty -m x")
        assert wait_until(lambda: (last_plain(s) or '').endswith(LOVE), 10, s), s.probe.read_text()
        time.sleep(1.0)                                  # background `record` calls would be done by now
        log = tmp_path / "events.jsonl"
        assert not log.exists() or log.read_text() == "", log.read_text()
