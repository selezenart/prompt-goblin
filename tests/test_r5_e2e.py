"""Round 5 end-to-end tests: the REAL goblin CLI in isolated pty shells (bash and zsh).

Covers SOW AC1/AC2/AC5/AC8 (bash, zsh live sleep), pet/feed/sleep on the next prompt and the
config -> baked idle path. Everything lives in a temp HOME/ZDOTDIR/XDG; the repo and the real
home are never touched. Idle is set tiny via config.toml (idle_minutes = 0.05 -> 3 s) and every
wait is a tolerant poll, never an exact second.
"""
from __future__ import annotations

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

ROOT = Path(__file__).resolve().parent.parent
REAL = Path(sys.executable).parent / "goblin"
PY = Path(sys.executable)

assert REAL.exists(), "goblin console script missing next to %s: run `pip install -e .`" % sys.executable

OK, SAD, LOVE, SLEEPY, SNORT = "(o . o)", "(; _ ;)", "(^ 3 ^)~", "(- . -) z", "(o . O)*snort*"
IDLE_S = 3  # idle_minutes = 0.05

_bash_bins = []
for _b in (None, "/bin/bash"):
    if _b is None or Path(_b).exists():
        _bash_bins.append(_b)
BASHES = pytest.mark.parametrize("bashbin", _bash_bins, ids=lambda b: b or "path-bash")
needs_zsh = pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not installed")


# ---------------------------------------------------------------- helpers
def _env(tmp: Path) -> dict:
    return {"HOME": str(tmp / "home"), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
            "XDG_STATE_HOME": str(tmp / "state"), "XDG_CONFIG_HOME": str(tmp / "config"),
            "XDG_DATA_HOME": str(tmp / "data"), "USELESS_FRIENDS_EVENTS": str(tmp / "events.jsonl"),
            "GIT_CEILING_DIRECTORIES": str(tmp), "LANG": "en_US.UTF-8"}


def write_config(tmp: Path, text: str) -> None:
    d = tmp / "config" / "prompt-goblin"
    d.mkdir(parents=True, exist_ok=True)
    (d / "config.toml").write_text(text)


def refresh(tmp: Path, force: bool = False) -> None:
    """Compile config.toml into config.cache.json (what init will bake) with the isolated env."""
    (tmp / "home").mkdir(parents=True, exist_ok=True)
    r = subprocess.run([str(PY), "-I", "-c",
                        "import sys;sys.path.insert(0,%r);from prompt_goblin import config;config.refresh_cache(%r)"
                        % (str(ROOT / "src"), force)],
                       env=_env(tmp), capture_output=True, text=True, cwd=str(tmp))
    assert r.returncode == 0 and r.stderr == "", r.stderr


def init_first_line(tmp: Path, shell: str) -> str:
    r = subprocess.run([str(REAL), "init", shell], env=_env(tmp), capture_output=True, text=True, cwd=str(tmp))
    assert r.returncode == 0, r.stderr
    return r.stdout.splitlines()[0]


def install_goblin(tmp: Path) -> Path:
    """tmp/bin/goblin = argv-logging wrapper around the real CLI."""
    b = tmp / "bin"
    b.mkdir(parents=True, exist_ok=True)
    dst = b / "goblin"
    dst.write_text('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s/argv.log"\nexec "%s" "$@"\n' % (tmp, REAL))
    dst.chmod(dst.stat().st_mode | stat.S_IXUSR)
    return dst


def argv_lines(tmp: Path):
    time.sleep(0.4)  # `record` runs in the background
    f = tmp / "argv.log"
    return f.read_text().splitlines() if f.exists() else []


def mk(tmp, shell, monkeypatch=None, bashbin=None, tmout=True, rc_before="", rc_extra="", idle_minutes=0.05, **kw):
    """Real-CLI session. A probe appends '<exit>|<plain segment>' for every prompt."""
    tmp = Path(tmp)
    install_goblin(tmp)
    if idle_minutes is not None:
        write_config(tmp, "idle_minutes = %s\n" % idle_minutes)
        refresh(tmp)
    probe = tmp / "r5probe.log"
    if shell == "zsh":
        pre = "TMOUT=3600\n" if tmout else ""  # supported way to switch live sleep off
        rc = pre + rc_before + '\neval "$(goblin init zsh)"\n' + (
            '__r5probe() { print -r -- "$?|$GOBLIN_SEGMENT_PLAIN" >> "%s"; }\n'
            "autoload -Uz add-zsh-hook; add-zsh-hook precmd __r5probe\n" % probe) + rc_extra
    else:
        # The user's PROMPT_COMMAND must exist BEFORE bash-preexec is loaded (upstream rule: appending
        # to it afterwards makes bash-preexec miss the first command). Our precmd runs before it.
        rc = rc_before + (
            '\nPROMPT_COMMAND="${PROMPT_COMMAND:+$PROMPT_COMMAND;}"\'echo "$?|$GOBLIN_SEGMENT_PLAIN" >> "%s"\'\n'
            % probe) + 'eval "$(goblin init bash)"\n' + rc_extra
    env_extra = {"PATH": "%s:/usr/bin:/bin:/usr/sbin:/sbin" % (tmp / "bin")}
    if bashbin:
        assert monkeypatch is not None
        monkeypatch.setenv("GOBLIN_TEST_BASH", bashbin)
    else:
        if monkeypatch is not None:
            monkeypatch.delenv("GOBLIN_TEST_BASH", raising=False)
    s = Session(tmp, shell=shell, hook=False, with_stub=False, rc_extra=rc, env_extra=env_extra, **kw)
    s.probe = probe
    return s


def probes(s):
    time.sleep(0.25)
    return s.probe.read_text().splitlines() if s.probe.exists() else []


def last(s):
    return probes(s)[-1]


def drain(s, secs=0.3):
    try:
        s.child.expect_exact("\0never\0", timeout=secs)
    except (pexpect.TIMEOUT, pexpect.EOF):
        pass


def R(s, line):
    """Run one line, then swallow any prompt redraw so the next command starts in sync."""
    n = len(probes(s))
    out = s.run(line)
    try:
        s.child.expect_exact("\0never\0", timeout=0.4)
    except (pexpect.TIMEOUT, pexpect.EOF):
        out += s.child.before or ""
    # Busy machine: a late redraw can match the marker before this line's prompt was probed. Wait for
    # the new probe line (never for a particular face: a stale face in a new line must still fail).
    end = time.time() + 5
    while len(probes(s)) <= n and time.time() < end:
        time.sleep(0.05)
    assert len(probes(s)) > n, "no new prompt within 5 s after %r" % line
    return out


def E(s):
    out = s.enter()
    drain(s, 0.4)
    return out


def state_file(tmp):
    f = list((Path(tmp) / "state").rglob("state.json"))
    return f[0] if f else None


def wait_until(pred, secs=15.0, s=None):
    end = time.time() + secs
    while time.time() < end:
        if pred():
            return True
        drain(s) if s is not None else time.sleep(0.1)
    return False


# ---------------------------------------------------------------- AC1 / AC2 / AC8 bash
@BASHES
def test_bash_ac1_init_shows_goblin_real_cli(tmp_path, monkeypatch, bashbin):
    with mk(tmp_path, "bash", monkeypatch, bashbin) as s:
        # (the probe runs before our precmd on the very first prompt, so judge the next prompt)
        out = R(s, "echo HOOK=$GOBLIN_HOOK/$GOBLIN_HOOK_SHELL")
        assert last(s) == "0|" + OK, probes(s)
        assert "HOOK=1/bash" in out
        assert OK in out, "the face must be visible in the prompt text"
        assert "Traceback" not in out and "Done" not in out


@BASHES
def test_bash_ac2_false_gives_sad_and_badge_on_next_prompt(tmp_path, monkeypatch, bashbin):
    with mk(tmp_path, "bash", monkeypatch, bashbin) as s:
        out = R(s, "false")
        assert "[1]" in out and SAD in out, out  # visible in the prompt text itself
        assert last(s) == "1|[1] " + SAD


@BASHES
def test_bash_ac2_decay_non_ok_then_ok(tmp_path, monkeypatch, bashbin):
    with mk(tmp_path, "bash", monkeypatch, bashbin) as s:
        R(s, "false")
        seen = []
        for _ in range(8):
            R(s, "true")
            seen.append(last(s).split("|", 1)[1])
            if seen[-1] == OK:
                break
        assert seen[-1] == OK, seen
        assert seen[0] != OK, seen  # still not ok right after the failure
        assert all(x != OK for x in seen[:-1]), seen


@BASHES
def test_bash_ac2_empty_enter_changes_nothing(tmp_path, monkeypatch, bashbin):
    with mk(tmp_path, "bash", monkeypatch, bashbin) as s:
        R(s, "false")
        R(s, "true")
        seg = last(s)
        snap = state_file(tmp_path).read_text()
        n_probe, n_argv = len(probes(s)), len(argv_lines(tmp_path))
        for _ in range(4):
            E(s)
        time.sleep(0.4)
        assert state_file(tmp_path).read_text() == snap
        assert len(argv_lines(tmp_path)) == n_argv, "empty Enter must not call goblin"
        assert set(p.split("|", 1)[1] for p in probes(s)[n_probe:]) == {seg.split("|", 1)[1]}


@BASHES
def test_bash_ac8_no_command_arguments_in_argv(tmp_path, monkeypatch, bashbin):
    with mk(tmp_path, "bash", monkeypatch, bashbin) as s:
        R(s, "echo s3cr3t-arg hunter2xyz && false")
        R(s, "hunter2xyz s3cr3t-token")
        R(s, "git commit -m s3cr3tmsg")
        R(s, "rm -rf /nonexistent-s3cr3t-dir")
        text = "\n".join(argv_lines(tmp_path))
        assert text.strip()
        for needle in ("s3cr3t", "hunter2xyz", "nonexistent"):
            assert needle not in text, text
        assert "--w1=echo" in text


@BASHES
def test_bash_ac8_leading_space_with_ignorespace(tmp_path, monkeypatch, bashbin):
    with mk(tmp_path, "bash", monkeypatch, bashbin, rc_before="HISTCONTROL=ignorespace") as s:
        R(s, "printenv HOME >/dev/null")
        R(s, " echo s3cr3t-lead hunter2xyz; false")  # leading space: not saved in history
        R(s, " s3cr3t-cmd-name s3cr3t-arg2")
        R(s, "true")
        lines = argv_lines(tmp_path)
        text = "\n".join(lines)
        assert "s3cr3t" not in text and "hunter2xyz" not in text, text
        # the unsaved command must not reuse the previous command's word (printenv)
        rec = [l for l in lines if l.startswith("record") and "--exit=1" in l]
        assert rec and "--w1=printenv" not in rec[0], lines
        # the user's privacy setting is back after the first prompt
        assert "HC=ignorespace" in R(s, "echo HC=$HISTCONTROL")


# ---------------------------------------------------------------- AC5 bash snort
@BASHES
def test_bash_ac5_snort_after_idle_gap_only_once(tmp_path, monkeypatch, bashbin):
    with mk(tmp_path, "bash", monkeypatch, bashbin) as s:
        R(s, "true")
        time.sleep(IDLE_S + 1.5)
        R(s, "true")
        assert last(s) == "0|" + SNORT
        R(s, "true")
        assert last(s).split("|", 1)[1] == OK
        idle = [int(m.group(1)) for l in argv_lines(tmp_path) for m in [re.search(r"--idle-s=(\d+)", l)] if m]
        assert max(idle) >= IDLE_S, idle


@BASHES
def test_bash_ac5_failure_after_gap_is_sad_not_snort(tmp_path, monkeypatch, bashbin):
    with mk(tmp_path, "bash", monkeypatch, bashbin) as s:
        R(s, "true")
        time.sleep(IDLE_S + 1.5)
        R(s, "false")
        assert last(s) == "1|[1] " + SAD


@BASHES
def test_bash_ac5_time_inside_command_does_not_count(tmp_path, monkeypatch, bashbin):
    with mk(tmp_path, "bash", monkeypatch, bashbin) as s:
        R(s, "sleep %d" % (IDLE_S + 2))
        assert SNORT not in last(s)
        R(s, "true")
        assert SNORT not in last(s)
        assert last(s).split("|", 1)[1] == OK


@BASHES
def test_bash_no_live_sleep_without_keypress(tmp_path, monkeypatch, bashbin):
    """Bash has no TMOUT trap: waiting alone never changes the prompt or calls goblin."""
    with mk(tmp_path, "bash", monkeypatch, bashbin) as s:
        n = len(argv_lines(tmp_path))
        time.sleep(IDLE_S + 1.5)
        drain(s)
        assert len(argv_lines(tmp_path)) == n
        assert s.child.isalive()


# ---------------------------------------------------------------- pet / feed / sleep
@BASHES
def test_bash_pet_feed_sleep_visible_on_next_prompt(tmp_path, monkeypatch, bashbin):
    with mk(tmp_path, "bash", monkeypatch, bashbin, idle_minutes=1) as s:  # 1 min: a slow run must not count as idle
        R(s, "false")
        out = R(s, "goblin pet")
        assert "goblin" in out.lower()  # the cute line
        assert last(s) == "0|" + LOVE
        R(s, "true")
        R(s, "goblin feed")
        assert last(s) == "0|" + LOVE
        R(s, "goblin sleep")
        assert last(s) == "0|" + SLEEPY
        R(s, "true")  # next real command: snort, then the command mood
        assert last(s) == "0|" + SNORT
        R(s, "true")
        assert last(s).split("|", 1)[1] == OK


@needs_zsh
def test_zsh_pet_feed_sleep_visible_on_next_prompt(tmp_path):
    with mk(tmp_path, "zsh", idle_minutes=1) as s:
        R(s, "false")
        out = R(s, "goblin pet")
        assert "goblin" in out.lower()
        assert last(s) == "0|" + LOVE
        R(s, "goblin feed")
        assert last(s) == "0|" + LOVE
        R(s, "goblin sleep")
        assert last(s) == "0|" + SLEEPY
        R(s, "true")
        assert last(s) == "0|" + SNORT
        R(s, "true")
        assert last(s).split("|", 1)[1] == OK


# ---------------------------------------------------------------- zsh live sleep (AC5)
@needs_zsh
def test_zsh_ac5_falls_asleep_without_keypress_then_snort_once(tmp_path):
    with mk(tmp_path, "zsh", tmout=False) as s:
        R(s, "true")
        assert wait_until(lambda: any("--no-cmd --idle-s=" in l for l in argv_lines(tmp_path)),
                          secs=20, s=s), "no live-sleep call without a keypress"
        drain(s)
        s.child.sendline("print -r -- SEG=$GOBLIN_SEGMENT_PLAIN")
        s.child.expect(r"SEG=\(- \. -\) z")
        s.wait_prompt()
        drain(s, 0.4)
        assert last(s) == "0|" + SNORT  # the print above was the first command after sleeping
        R(s, "true")  # only once
        assert last(s).split("|", 1)[1] == OK
        assert s.child.isalive()


@needs_zsh
def test_zsh_ac5_live_sleep_fires_once_per_prompt(tmp_path):
    with mk(tmp_path, "zsh", tmout=False) as s:
        assert wait_until(lambda: any("--no-cmd --idle-s=" in l for l in argv_lines(tmp_path)), secs=20, s=s), \
            "no live-sleep call"
        time.sleep(IDLE_S * 2 + 1)  # more TMOUT periods
        drain(s)
        n = len([l for l in argv_lines(tmp_path) if "--no-cmd --idle-s=" in l])
        assert n == 1, n


@needs_zsh
def test_zsh_ac5_time_inside_command_does_not_count(tmp_path):
    with mk(tmp_path, "zsh", tmout=False) as s:
        R(s, "sleep %d" % (IDLE_S + 2))
        assert SNORT not in last(s)
        R(s, "true")
        assert last(s).split("|", 1)[1] == OK


@needs_zsh
def test_zsh_user_tmout_switches_live_sleep_off(tmp_path):
    with mk(tmp_path, "zsh", tmout=True) as s:
        time.sleep(IDLE_S + 2)
        drain(s)
        assert not [l for l in argv_lines(tmp_path) if "--no-cmd --idle-s=" in l]
        assert "T=3600" in R(s, "print -r -- T=$TMOUT")


@needs_zsh
def test_zsh_ac1_ac2_ac8_real_cli_smoke(tmp_path):
    """zsh counterparts of the bash checks (full zsh coverage is in test_r3_zsh_real.py)."""
    with mk(tmp_path, "zsh") as s:
        assert probes(s)[0] == "0|" + OK
        R(s, "false")
        assert last(s) == "1|[1] " + SAD
        R(s, "echo s3cr3t-arg hunter2xyz")
        assert "s3cr3t" not in "\n".join(argv_lines(tmp_path))


# ---------------------------------------------------------------- T16 config -> baked idle
@pytest.mark.parametrize("shell", ["bash", "zsh"])
def test_config_idle_minutes_baked_into_init(tmp_path, shell):
    write_config(tmp_path, "# comment\nidle_minutes = 0.05  # three seconds\n")
    refresh(tmp_path)
    assert init_first_line(tmp_path, shell) == "__GOBLIN_IDLE_S=%d" % IDLE_S


@pytest.mark.parametrize("val", ["0", "-5", "1441", "99999", "nan", "inf", '"abc"', "true", ""])
def test_config_bad_idle_minutes_falls_back_to_default(tmp_path, val):
    write_config(tmp_path, "idle_minutes = %s\n" % val)
    refresh(tmp_path)
    assert init_first_line(tmp_path, "bash") == "__GOBLIN_IDLE_S=600"


def test_config_upper_bound_accepted(tmp_path):
    write_config(tmp_path, "idle_minutes = 1440\n")
    refresh(tmp_path)
    assert init_first_line(tmp_path, "zsh") == "__GOBLIN_IDLE_S=86400"


def test_config_missing_writes_defaults_and_corrupt_cache_repaired(tmp_path):
    refresh(tmp_path)  # no config.toml at all
    cache = next((tmp_path / "state").rglob("config.cache.json"))
    assert init_first_line(tmp_path, "bash") == "__GOBLIN_IDLE_S=600"
    cache.write_text("{not json")
    assert init_first_line(tmp_path, "bash") == "__GOBLIN_IDLE_S=600"  # corrupt cache never breaks init
    refresh(tmp_path)
    assert "idle_minutes" in cache.read_text()


def test_config_change_is_picked_up_by_refresh(tmp_path):
    write_config(tmp_path, "idle_minutes = 5\n")
    refresh(tmp_path)
    assert init_first_line(tmp_path, "bash") == "__GOBLIN_IDLE_S=300"
    time.sleep(0.05)
    write_config(tmp_path, "idle_minutes = 2.5\n")
    refresh(tmp_path)
    assert init_first_line(tmp_path, "bash") == "__GOBLIN_IDLE_S=150"


def test_config_unknown_keys_ignored(tmp_path):
    write_config(tmp_path, 'bogus = 1\nidle_minutes = 1\nname = "a # b"\n')
    refresh(tmp_path)
    assert init_first_line(tmp_path, "bash") == "__GOBLIN_IDLE_S=60"
