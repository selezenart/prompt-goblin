"""T22f: the garden glance end to end. Real goblin CLI; pty zsh and bash (A.8), plus CLI-level cases.

Everything lives in tmp_path (HOME, XDG_*, event log). The window cache is written by hand, so no
osascript/xwininfo ever runs and the real desktop is never asked.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from goblin_bin import GOBLIN, bash_bins
from shellpty import Session

_SH = [pytest.param("zsh", None, id="zsh",
                    marks=pytest.mark.skipif(shutil.which("zsh") is None, reason="no zsh")),
       pytest.param("bash", None, id="bash")]
_SH += [pytest.param("bash", b, id="bash-/bin/bash") for b in bash_bins()[1:]]
SHELLS = pytest.mark.parametrize("shell,bashbin", _SH)

HAPPY_R, HAPPY_L = "( ^ v ^)", "(^ v ^ )"
WORRY_R = "( o ~ o)"
OK_R = "( o . o)"


def garden(change="grow", x=1000, y=500):
    return json.dumps({"v": 1, "ts": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
                       "source": "commit-garden", "event": "garden",
                       "data": {"stage": 3, "health": 0.9, "change": change, "x": x, "y": y,
                                "screen": None}}) + "\n"


def append(tmp, line):
    with open(Path(tmp) / "events.jsonl", "a") as f:
        f.write(line)


def write_win(tmp, tty, x=100, w=200):
    key = tty[len("/dev/"):].replace("/", "-")
    d = Path(tmp) / "state" / "prompt-goblin" / "win"
    d.mkdir(parents=True, exist_ok=True)
    (d / ("tty-%s.json" % key)).write_text(json.dumps(
        {"v": 1, "ts": time.time(), "method": "osascript-terminal", "x": x, "y": 0, "w": w, "h": 100}))


def mk(tmp, shell, bashbin=None, monkeypatch=None, cfg=""):
    tmp = Path(tmp)
    (tmp / "bin").mkdir(parents=True, exist_ok=True)
    (tmp / "bin" / "goblin").symlink_to(GOBLIN)
    if cfg:
        p = tmp / "config" / "prompt-goblin" / "config.toml"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(cfg)
    probe = tmp / "probe.log"
    if shell == "zsh":
        rc = ('TMOUT=3600\neval "$(goblin init zsh)"\n'
              '__probe() { print -r -- "P[$GOBLIN_SEGMENT_PLAIN]" >> "%s"; }\n'
              "add-zsh-hook precmd __probe\n" % probe)
    else:
        if bashbin and monkeypatch:
            monkeypatch.setenv("GOBLIN_TEST_BASH", bashbin)
        rc = ('eval "$(goblin init bash)"\n'
              'PROMPT_COMMAND="${PROMPT_COMMAND:+$PROMPT_COMMAND;}"\'echo "P[$GOBLIN_SEGMENT_PLAIN]" >> "%s"\'\n'
              % probe)
    env = {"PATH": "%s:/usr/bin:/bin:/usr/sbin:/sbin" % (tmp / "bin"), "SHELL": "/bin/" + shell,
           "NO_COLOR": "1", "GOBLIN_DEBUG": ""}
    s = Session(tmp, shell=shell, hook=False, with_stub=False, rc_extra=rc, env_extra=env, timeout=30)
    s.probe = probe
    return s


def prime(s):
    """Two commands and a pause: the log exists (record is async) and the glance cursor is at its end."""
    s.run("true")                  # bash: the first command can pass before bash-preexec is armed
    s.run("true")
    time.sleep(0.5)
    s.run("true")
    time.sleep(0.3)


def last_probe(s):
    time.sleep(0.15)
    lines = [l for l in s.probe.read_text().splitlines() if l.startswith("P[")]
    return lines[-1]


def get_tty(s):
    s.child.sendline("tty; echo DONE_$((40+2))")
    s.child.expect(r"(/dev/\S+)\r?\n(?:.*\n)*?.*DONE_42", timeout=10)
    tty = s.child.match.group(1)
    s.wait_prompt()
    return tty


@SHELLS
def test_glance_shows_once_then_mood_again(tmp_path, shell, bashbin, monkeypatch):
    with mk(tmp_path, shell, bashbin, monkeypatch) as s:
        prime(s)
        append(tmp_path, garden("grow"))
        s.enter()
        assert HAPPY_R not in last_probe(s)   # empty Enter does not read or consume
        s.run("true")
        assert HAPPY_R in last_probe(s)       # default plant_side right, no window cache
        s.run("true")
        assert HAPPY_R not in last_probe(s) and "(o . o)" in last_probe(s)


@SHELLS
def test_empty_enter_does_not_consume(tmp_path, shell, bashbin, monkeypatch):
    with mk(tmp_path, shell, bashbin, monkeypatch) as s:
        prime(s)
        append(tmp_path, garden("grow"))
        s.run("true")
        assert HAPPY_R in last_probe(s)
        append(tmp_path, garden("wilt"))
        s.run("goblin pet >/dev/null")          # a goblin command: not consumed
        assert WORRY_R not in last_probe(s)
        s.enter()
        assert WORRY_R not in last_probe(s)
        s.run("true")
        assert WORRY_R in last_probe(s)         # shown over the love face


@SHELLS
def test_sad_postpones_the_glance(tmp_path, shell, bashbin, monkeypatch):
    with mk(tmp_path, shell, bashbin, monkeypatch) as s:
        prime(s)
        append(tmp_path, garden("grow"))
        s.run("false")
        assert HAPPY_R not in last_probe(s)
        seen = False
        for _ in range(6):
            s.run("true")
            if HAPPY_R in last_probe(s):
                seen = True
                break
        assert seen, "a postponed glance must show once the mood is ok again"


@SHELLS
def test_window_cache_steers_left_and_right(tmp_path, shell, bashbin, monkeypatch):
    with mk(tmp_path, shell, bashbin, monkeypatch) as s:
        tty = get_tty(s)
        write_win(tmp_path, tty, x=100, w=200)      # window centre x=200
        prime(s)
        append(tmp_path, garden("grow", x=1000))
        s.run("true")
        assert HAPPY_R in last_probe(s)
        append(tmp_path, garden("grow", x=-500))
        s.run("true")
        assert HAPPY_L in last_probe(s)


@SHELLS
def test_garden_glance_false_never_shows(tmp_path, shell, bashbin, monkeypatch):
    with mk(tmp_path, shell, bashbin, monkeypatch, cfg="garden_glance = false\n") as s:
        prime(s)
        append(tmp_path, garden("grow"))
        for _ in range(3):
            s.run("true")
            assert HAPPY_R not in last_probe(s)


# ---- CLI level ----
def cli(tmp, *args):
    env = dict(os.environ, NO_COLOR="1")
    env.pop("GOBLIN_DEBUG", None)
    return subprocess.run([str(GOBLIN), *args], env=env, cwd=str(tmp), capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=60)


def test_prompt_accepts_tty_flag_both_forms(tmp_path):
    for a in (["--tty=/dev/ttys999"], ["--tty", "/dev/ttys999"]):
        r = cli(tmp_path, "prompt", "--shell=zsh", "--exit=0", "--w1=ls", *a)
        assert r.returncode == 0 and r.stderr == "" and "(o . o)" in r.stdout


def test_prompt_hostile_tty_is_ignored(tmp_path):
    (tmp_path / "events.jsonl").write_text("")
    cli(tmp_path, "prompt", "--shell=zsh", "--exit=0", "--w1=ls")
    append(tmp_path, garden("grow"))
    for bad in ("--tty=../../etc/passwd", "--tty=/dev/../x", "--tty=-", "--tty="):
        r = cli(tmp_path, "prompt", "--shell=zsh", "--exit=0", "--w1=ls", bad)
        assert r.returncode == 0 and r.stderr == ""


def test_record_accepts_tty_and_calls_refresh(tmp_path, monkeypatch):
    from prompt_goblin import cli as c, state, winpos
    calls = []
    monkeypatch.setattr(winpos, "refresh_if_due", lambda tty, cfg, st: calls.append(tty))
    st = state.load_state()
    st["garden_seen_ts"] = time.time()
    state.save_state(st)
    c.main(["record", "--exit=0", "--w1=ls", "--duration=1", "--tty=/dev/ttys777"])
    assert calls == ["/dev/ttys777"]
    c.main(["record", "--exit=0", "--w1=ls", "--duration=1"])      # no tty: no call
    assert calls == ["/dev/ttys777"]


def test_record_calls_refresh_even_when_events_are_off(tmp_path, monkeypatch):
    from prompt_goblin import cli as c, winpos
    p = tmp_path / "config" / "prompt-goblin" / "config.toml"
    p.parent.mkdir(parents=True)
    p.write_text("events = false\n")
    calls = []
    monkeypatch.setattr(winpos, "refresh_if_due", lambda tty, cfg, st: calls.append(tty))
    c.main(["record", "--exit=0", "--w1=ls", "--tty=/dev/ttys5"])
    assert calls == ["/dev/ttys5"]


def doctor(tmp, **extra):
    env = dict(os.environ, GOBLIN_HOOK="1", GOBLIN_HOOK_SHELL="zsh", **extra)
    env.pop("GOBLIN_DEBUG", None)
    r = subprocess.run([str(GOBLIN), "doctor"], env=env, cwd=str(tmp), capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=120)
    rows = {}
    for line in r.stdout.splitlines():
        m = re.match(r"^(ok|warn|fail)\s{2,}(\S+)\s{2}(.*)$", line)
        assert m, line
        rows[m.group(2)] = (m.group(1), m.group(3))
    return r, rows


def test_doctor_garden_window_direction_lines(tmp_path):
    r, rows = doctor(tmp_path, SSH_CONNECTION="1 2 3 4")
    assert r.returncode == 0 and r.stderr == ""
    for k in ("garden", "window", "direction"):
        assert k in rows, rows
    assert rows["garden"][0] == "warn" and "no garden events" in rows["garden"][1]
    assert rows["window"][0] == "warn" and "no terminal" in rows["window"][1] and "plant_side" in rows["window"][1]
    assert rows["direction"][0] == "ok"


def test_doctor_window_row_for_a_tty_in_process(tmp_path, monkeypatch):
    from prompt_goblin import cli as c
    monkeypatch.setattr(os, "ttyname", lambda fd: "/dev/ttys901")
    monkeypatch.setenv("SSH_CONNECTION", "1 2 3 4")
    monkeypatch.delenv("TMUX", raising=False)
    (tmp_path / "events.jsonl").write_text(garden("grow", x=1000, y=500))
    w, d = c._doctor_window({"garden_glance": True, "plant_side": "left"})
    assert w[0] == "warn" and "unknown (ssh)" in w[2] and "plant_side = left" in w[2]
    assert d[0] == "ok" and d[2].startswith("left")


def test_doctor_shows_last_garden_event_sanitized(tmp_path):
    evil = {"v": 1, "ts": "2026-12-11T10:02:00+01:00\x1b[31m", "source": "commit-garden", "event": "garden",
            "data": {"change": "grow", "x": 1, "y": 2}}
    append(tmp_path, garden("wilt", x=5, y=6))
    append(tmp_path, json.dumps(evil) + "\n")           # hostile line is the newest one
    r, rows = doctor(tmp_path, SSH_CONNECTION="1 2 3 4")
    assert rows["garden"][0] == "ok" and "time unknown" in rows["garden"][1]
    assert "\x1b" not in r.stdout and "[31m" not in r.stdout


def test_doctor_glance_off(tmp_path):
    p = tmp_path / "config" / "prompt-goblin" / "config.toml"
    p.parent.mkdir(parents=True)
    p.write_text("garden_glance = false\n")
    cli(tmp_path, "init", "zsh")
    r, rows = doctor(tmp_path)
    assert rows["garden"][0] == "ok" and "glance off" in rows["garden"][1]


def test_doctor_direction_uses_cached_window(tmp_path):
    append(tmp_path, garden("grow", x=1000, y=500))
    r, rows = doctor(tmp_path, SSH_CONNECTION="1 2 3 4")
    assert rows["direction"][1].startswith("right")      # no window: plant_side default


@pytest.mark.parametrize("gx,side", [(1000, "right"), (-500, "left")])
def test_doctor_window_and_direction_success(tmp_path, monkeypatch, gx, side):
    from prompt_goblin import cli as c, winpos
    monkeypatch.setattr(os, "ttyname", lambda fd: "/dev/ttys901")
    monkeypatch.setattr(winpos, "locate", lambda tty, foreground=False: {
        "method": "xdotool", "x": 100, "y": 50, "w": 200, "h": 300})
    monkeypatch.setenv("USELESS_FRIENDS_EVENTS", str(tmp_path / "events.jsonl"))
    (tmp_path / "events.jsonl").write_text(garden("grow", x=gx, y=500))
    w, d = c._doctor_window({"garden_glance": True, "plant_side": "left" if side == "right" else "right"})
    assert w[0] == "ok" and "xdotool: x=100 y=50 w=200 h=300" in w[2]
    assert d[0] == "ok" and d[2].startswith(side) and "plant is %d px to the %s" % (abs(gx - 200), side) in d[2]


def test_doctor_huge_coordinate_and_locate_once(tmp_path, monkeypatch):
    from prompt_goblin import cli as c, winpos
    calls = []
    monkeypatch.setattr(os, "ttyname", lambda fd: "/dev/ttys901")
    monkeypatch.setattr(winpos, "locate", lambda tty, foreground=False: calls.append(1) or {
        "method": "xdotool", "x": 100, "y": 50, "w": 200, "h": 300})
    monkeypatch.setenv("USELESS_FRIENDS_EVENTS", str(tmp_path / "events.jsonl"))
    (tmp_path / "events.jsonl").write_text(garden("grow", x=10 ** 400, y=5))
    w, d = c._doctor_window({"garden_glance": True})
    assert d[0] == "ok" and len(d[2]) < 120 and len(calls) == 1


@pytest.mark.parametrize("env", [
    {"USELESS_FRIENDS_EVENTS": "/x/ev.jsonl"},
    {"XDG_DATA_HOME": "rel/dir"},
    {"XDG_DATA_HOME": ""},
    {"XDG_DATA_HOME": "/abs/xdg"},
    {},
])
def test_cli_events_path_matches_events_module(monkeypatch, env):
    from prompt_goblin import cli as c, events
    for k in ("USELESS_FRIENDS_EVENTS", "XDG_DATA_HOME"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert c._events_path() == events.events_path()


@pytest.mark.parametrize("tty", [
    "/dev/ttys003", "/dev/pts/4", "/dev/tty", "/dev/", "/dev", "/dev//", "/dev/pts//4", "/dev/../etc/passwd",
    "/dev/a..b", "/etc/passwd", "ttys003", "", None, 5, b"/dev/ttys1", "/dev/ttys0\\n", "/dev/ttys0\n",
    "/dev/tty s1", "/dev/tty\\x1b[31m", "/dev/ttyé1", "/dev/tty٣", "/dev/" + "a" * 100, "/dev/tty;rm",
    "/dev/-", "/dev/./x", "/dev/pts/4/",
])
def test_cli_tty_key_matches_winpos(tty):
    from prompt_goblin import cli as c, winpos
    assert c._tty_key(tty) == winpos.ttykey(tty)
