"""T27a: `goblin status --animate` end to end in a pty. Isolated HOME/XDG, nothing real is touched.

Every child is read until it ends, tests wait for text and not for time, and children are killed and
reaped in a finally block.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import pytest

pexpect = pytest.importorskip("pexpect")

SRC = str(Path(__file__).resolve().parent.parent / "src")
REAL = Path(sys.executable).parent / "goblin"
HIDE, SHOW = "\x1b[?25l", "\x1b[?25h"
SHOW_RE = r"\x1b\[\?25h"
DRIVER = """\
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, %r)
from prompt_goblin import animate, cli
animate.TICK = float(sys.argv[1])
sys.exit(cli.main(['status'] + sys.argv[2:]))
""" % SRC


@pytest.fixture
def env(tmp_path):
    (tmp_path / "home").mkdir()
    (tmp_path / "cwd").mkdir()
    driver = tmp_path / "driver.py"
    driver.write_text(DRIVER)
    e = {
        "HOME": str(tmp_path / "home"), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "TERM": "xterm-256color",
        "PYTHONUTF8": "1", "XDG_STATE_HOME": str(tmp_path / "state"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_DATA_HOME": str(tmp_path / "data"),
        "USELESS_FRIENDS_EVENTS": str(tmp_path / "events.jsonl"), "GIT_CEILING_DIRECTORIES": str(tmp_path),
    }
    e["_driver"], e["_cwd"], e["_tmp"] = str(driver), str(tmp_path / "cwd"), str(tmp_path)
    set_mood(e, "ok")
    return e


def set_mood(env, mood):
    d = Path(env["XDG_STATE_HOME"]) / "prompt-goblin"
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "state.tmp"
    tmp.write_text(json.dumps({"v": 1, "mood": mood, "mood_age": 1}))
    os.replace(str(tmp), str(d / "state.json"))


def clean(env):
    return {k: v for k, v in env.items() if not k.startswith("_")}


def spawn(env, tick, *args, dim=(40, 100)):
    return pexpect.spawn(sys.executable, [env["_driver"], str(tick)] + list(args), env=clean(env),
                         cwd=env["_cwd"], encoding="utf-8", dimensions=dim, timeout=30)


def finish(child):
    """Read to the end, reap, return the rest of the output."""
    rest = child.read()
    child.close()
    return rest


def screen(text, width=300, height=60):
    """A small terminal: cursor up, erase line, erase below, \\r, \\n, cursor show/hide; colours ignored."""
    g = [[" "] * width for _ in range(height)]
    y = x = 0
    cursor = True
    for m in re.finditer(r"\x1b\[(\??[\d;]*)([A-Za-z])|(.)", text, re.S):
        arg, cmd, ch = m.groups()
        if cmd == "A":
            y = max(0, y - int(arg or 1))
        elif cmd == "K":
            g[y][x:] = [" "] * (width - x)
        elif cmd == "J":
            g[y][x:] = [" "] * (width - x)
            g[y + 1:] = [[" "] * width for _ in range(height - y - 1)]
        elif cmd in ("h", "l") and arg == "?25":
            cursor = cmd == "h"
        elif cmd:
            pass
        elif ch == "\r":
            x = 0
        elif ch == "\n":
            y += 1
        else:
            g[y][x] = ch
            x += 1
    return ["".join(r).rstrip() for r in g], cursor


def plain_screen(env):
    child = spawn(env, 0.01)         # same driver, no --animate
    try:
        out = finish(child)
    finally:
        child.close(force=True)
    return screen(out)[0]


def tree(root):
    return sorted(str(p.relative_to(root)) + ":" + str(p.stat().st_size) for p in Path(root).rglob("*"))


@pytest.mark.parametrize("mood", ("ok", "happy", "sad", "panic", "sleepy", "love"))
def test_ctrl_c_leaves_plain_status(env, mood):
    set_mood(env, mood)
    want = plain_screen(env)
    child = spawn(env, 0.01, "--animate")
    try:
        child.expect("mood      " + mood)
        child.expect(SHOW_RE)
        child.expect(SHOW_RE)             # a second frame (or the same block) is out
        child.sendintr()
        out = HIDE + child.before + child.after + finish(child)
    finally:
        child.close(force=True)
    assert child.exitstatus == 0
    got, cursor = screen(out)
    assert cursor and got == want


def test_mood_change_shows_while_playing(env):
    child = spawn(env, 0.01, "--animate")
    try:
        child.expect("mood      ok")
        set_mood(env, "sad")
        child.expect("mood      sad")
        set_mood(env, "panic")
        child.expect("mood      panic")
        child.sendintr()
        out = finish(child)
    finally:
        child.close(force=True)
    assert child.exitstatus == 0
    assert "mood      panic" in out


def test_pipe_equals_plain_and_creates_nothing(env):
    e = clean(env)
    before = tree(env["_tmp"])
    plain = subprocess.run([sys.executable, env["_driver"], "0.01"], env=e, cwd=env["_cwd"],
                           capture_output=True, text=True, timeout=30)
    anim = subprocess.run([sys.executable, env["_driver"], "0.01", "--animate"], env=e, cwd=env["_cwd"],
                          capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    assert anim.returncode == 0 and anim.stdout == plain.stdout and anim.stdout
    assert "\x1b" not in anim.stdout
    assert tree(env["_tmp"]) == before


@pytest.mark.parametrize("extra,drop,dim", [
    ({}, (), (40, 40)),                                    # too narrow
    ({}, (), (8, 100)),                                    # under 9 rows
    ({"NO_COLOR": "1"}, (), (40, 100)),
    ({}, ("TERM",), (40, 100)),
])
def test_it_does_not_play(env, extra, drop, dim):
    env = dict(env, **extra)
    child = pexpect.spawn(sys.executable, [env["_driver"], "0.01", "--animate"],
                          env={k: v for k, v in clean(env).items() if k not in drop},
                          cwd=env["_cwd"], encoding="utf-8", dimensions=dim, timeout=30)
    try:
        out = finish(child)
    finally:
        child.close(force=True)
    assert child.exitstatus == 0 and HIDE not in out and "mood      ok" in out


def test_config_color_false_does_not_play(env):
    cfg = Path(env["XDG_CONFIG_HOME"]) / "prompt-goblin"
    cfg.mkdir(parents=True)
    (cfg / "config.toml").write_text("color = false\n")
    child = spawn(env, 0.01, "--animate")
    try:
        out = finish(child)
    finally:
        child.close(force=True)
    assert child.exitstatus == 0 and HIDE not in out and "mood      ok" in out


def test_window_shrinks_while_playing(env):
    child = spawn(env, 0.01, "--animate")
    try:
        child.expect("mood      ok")
        child.setwinsize(40, 40)
        out = finish(child)               # it ends by itself
    finally:
        child.close(force=True)
    assert child.exitstatus == 0 and "(o . o)" in out


@pytest.mark.parametrize("sig", (signal.SIGTERM, signal.SIGHUP, signal.SIGKILL))
def test_signal_leaves_the_cursor_visible(env, sig):
    child = spawn(env, 30, "--animate")       # one frame, then nothing is written for 30 s
    try:
        child.expect(SHOW_RE)
        os.kill(child.pid, sig)
        out = child.before + child.after + finish(child)
    finally:
        child.close(force=True)
    assert child.signalstatus == sig
    assert screen(out)[1] is True and HIDE in out


def test_ctrl_c_in_a_half_read_frame_shows_the_cursor(env):
    # a slow terminal: it has read the start of the frame ("hide"), and the tty drops the rest on Ctrl-C
    child = pexpect.spawn(sys.executable, [env["_driver"], "0.01", "--animate"], env=clean(env), cwd=env["_cwd"],
                          encoding="utf-8", codec_errors="replace", dimensions=(40, 100), timeout=30)
    try:
        out = child.read_nonblocking(100, timeout=30)
        child.sendintr()
        out += finish(child)
    finally:
        child.close(force=True)
    assert HIDE in out and out.rfind(SHOW) > out.rfind(HIDE)
    assert child.exitstatus == 0


def test_a_second_ctrl_c_does_not_cut_off_the_status(env):
    # both signals at fixed places: one while playing, one while the status after it is being made
    Path(env["_driver"]).write_text(DRIVER.replace("sys.exit(", """\
import os, signal
lines = cli._status_lines
def again(st):
    os.kill(os.getpid(), signal.SIGINT)
    return lines(st)
def play(*args):
    cli._status_lines = again
    os.kill(os.getpid(), signal.SIGINT)
animate.play = play
sys.exit("""))
    child = spawn(env, 0.01, "--animate")
    try:
        out = finish(child)
    finally:
        child.close(force=True)
    assert child.exitstatus == 0 and "mood      ok" in out and "state     " in out


# --- job control through a real shell -------------------------------------------------------

SHELLS = [("/bin/zsh", ["-f", "-i"]), ("/bin/bash", ["--norc", "-i"])]


def shell(env, path, args):
    if not shutil.which(path) and not os.path.exists(path):
        pytest.skip(path + " missing")
    e = dict(clean(env), PS1="PP> ", PROMPT="PP> ", HISTFILE="/dev/null")
    return pexpect.spawn(path, args, env=e, cwd=env["_cwd"], encoding="utf-8", dimensions=(40, 100),
                         timeout=30)


def cmd(env, tick, tail=""):
    return "%s %s %s --animate%s" % (sys.executable, env["_driver"], tick, tail)


@pytest.mark.parametrize("path,args", SHELLS)
def test_ctrl_z_fg_ctrl_c(env, path, args):
    sh = shell(env, path, args)
    try:
        sh.expect("PP> ")
        sh.sendline(cmd(env, 0.05))
        sh.expect(SHOW_RE)
        sh.send("\x1a")
        sh.expect("PP> ")
        assert sh.before.rfind(SHOW) >= sh.before.rfind(HIDE)  # stopped with a visible cursor
        sh.sendline("fg")
        sh.expect(SHOW_RE)
        assert "\x1b[8A" not in sh.before.split(HIDE)[-1]     # the new block goes below, not over the shell
        sh.sendintr()
        sh.expect("state     ")                  # the normal status follows
        sh.sendline("echo code=$?; exit")
        sh.expect(r"code=0\r")
        sh.read()
    finally:
        sh.close(force=True)


@pytest.mark.parametrize("path,args", SHELLS)
def test_bg_and_ampersand_end_by_themselves(env, path, args):
    sh = shell(env, path, args)
    try:
        sh.expect("PP> ")
        sh.sendline(cmd(env, 0.05))
        sh.expect(SHOW_RE)
        sh.send("\x1a")
        sh.expect("PP> ")
        sh.sendline("bg")
        sh.expect("state     ")                  # printed the normal status once, then ended
        sh.sendline("echo one=$((1+1))")
        sh.expect("one=2")
        sh.sendline(cmd(env, 0.05, " &"))
        sh.expect("state     ")
        assert HIDE not in sh.before                     # it never played
        sh.sendline("wait; exit")
        sh.read()
    finally:
        sh.close(force=True)


@pytest.mark.parametrize("path,args", SHELLS)
def test_bg_keeps_what_the_shell_printed_since_ctrl_z(env, path, args):
    sh = shell(env, path, args)
    try:
        sh.expect("PP> ")
        sh.sendline(cmd(env, 0.05))
        out = ""
        for wait, send in ((SHOW_RE, "\x1a"), ("PP> ", "echo KEEP=$((1+1))\n"), ("KEEP=2", ""), ("PP> ", "bg\n"),
                           ("state     ", "")):
            sh.expect(wait)
            out += sh.before + sh.after
            sh.send(send)
        sh.sendline("wait; exit")
        sh.read()
    finally:
        sh.close(force=True)
    assert any("KEEP=2" in row for row in screen(out, width=1000, height=200)[0])
