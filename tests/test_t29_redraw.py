"""T29a: `goblin prompt --mood-line`, `redraw`, `status --brief --wake`, the whole-cell sleepy "z".

Shell logic: real zsh and bash in a pty with the stub goblin (the stub log shows every call). End to end: the
real goblin in a pty. Isolated HOME/ZDOTDIR/XDG_*/USELESS_FRIENDS_EVENTS; shells read only the rc file written
here. Tests wait for text, not time; children are closed and reaped in finally blocks.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time

import pytest

from goblin_bin import GOBLIN, bash_bins
from shellpty import HOOKS, MARK, Session

pexpect = pytest.importorskip("pexpect")

BASH = os.environ.get("GOBLIN_TEST_BASH") or shutil.which("bash")
BP = 'source "%s"\n__bp_adjust_histcontrol() { :; }\n' % (HOOKS / "bash-preexec.sh")
PIC = "mood      "                       # first text line of a drawn picture
SHELLS = ["zsh"] + (["bash"] if BASH else [])
PRINTED = ["bash"] if BASH else []        # T32: zsh no longer prints a picture on a mood change (it moves above the prompt)


def stub_session(tmp, shell, redraw=True, strict=True, idle_s=300, extra=None):
    pre = ("__GOBLIN_REDRAW=%s\n" % ("1" if redraw else ""))
    if shell == "bash":
        pre = BP + pre
    if strict:
        pre += "set -u\nset -e\n"
    return Session(tmp, shell=shell, rc_before_hook=pre, rc_extra="set +e" if strict else "",
                   idle_s=idle_s, env_extra=extra)


def calls(s):
    return s.log.read_text().splitlines() if s.log.exists() else []


def draws(s):
    return [c for c in calls(s) if c.startswith("status")]


# ---- shell logic with the stub -------------------------------------------------------------

@pytest.mark.parametrize("shell", PRINTED)
@pytest.mark.parametrize("strict", (True, False))
def test_draws_only_when_the_mood_changes(tmp_path, shell, strict):
    with stub_session(tmp_path, shell, strict=strict) as s:
        assert calls(s)[0].endswith("--no-cmd --mood-line") and draws(s) == []   # first prompt seeds, never draws
        s.run("export STUB_MOOD=sad")
        assert len(draws(s)) == 1 and draws(s)[0] == "status --brief"
        s.run("true")
        s.run("true")
        assert len(draws(s)) == 1                                                # same mood: nothing
        s.enter()
        assert len(draws(s)) == 1                                                # empty Enter: nothing
        s.run("export STUB_MOOD=ok")
        assert len(draws(s)) == 2
        s.run("export STUB_MOOD=love")
        s.run("export STUB_MOOD=love2")
        assert len(draws(s)) == 4
        assert all("--mood-line" in c for c in calls(s) if c.startswith("prompt"))


@pytest.mark.parametrize("shell", PRINTED)
def test_one_picture_per_prompt_and_reload_and_nested_are_silent(tmp_path, shell):
    with stub_session(tmp_path, shell, extra={"STUB_MOOD": "sad"}) as s:
        n = len(draws(s))
        assert n == 0                                                            # started sad: seeded, no picture
        s.run("export STUB_MOOD=ok")
        assert len(draws(s)) == 1                                                # one command, one picture
        rc = s.tmp / ("zdot/.zshrc" if shell == "zsh" else "bashrc")
        s.run("source %s" % rc)                                                  # re-load: seeds again, never draws
        assert len(draws(s)) == 1
        s.run("true")
        assert len(draws(s)) == 1


@pytest.mark.parametrize("shell", SHELLS)
def test_redraw_off_has_no_flag_and_no_status_call(tmp_path, shell):
    with stub_session(tmp_path, shell, redraw=False) as s:
        s.run("export STUB_MOOD=sad")
        s.run("true")
        c = calls(s)
        assert c and not [x for x in c if "--mood-line" in x] and draws(s) == []


@pytest.mark.parametrize("shell", PRINTED)
def test_redraw_turned_on_in_an_open_shell_does_not_draw_an_unchanged_mood(tmp_path, shell):
    # bash skips a re-load (__goblin_loaded), so the first-prompt seed never ran with redraw on
    with stub_session(tmp_path, shell, redraw=False, extra={"STUB_MOOD": "sad"}) as s:
        s.run("__GOBLIN_REDRAW=1")
        s.run("true")
        assert draws(s) == []                                                    # stored as shown, no picture
        s.run("export STUB_MOOD=ok")
        assert len(draws(s)) == 1                                                # a real change still draws


def test_zsh_trapalrm_never_asks_for_the_mood_or_draws(tmp_path):
    with stub_session(tmp_path, "zsh", idle_s=1) as s:
        s.run("export STUB_MOOD=sad")
        assert [c for c in draws(s) if "--frames" not in c] == []
        end = time.time() + 12                                                  # poll the log while the shell idles
        while time.time() < end and not [c for c in calls(s) if "999999999" in c]:
            try:
                s.child.expect_exact("\0never\0", timeout=0.2)
            except (pexpect.TIMEOUT, pexpect.EOF):
                pass
        alrm = [c for c in calls(s) if "999999999" in c]
        assert alrm and all("--mood-line" not in c for c in alrm)
        assert [c for c in draws(s) if "--frames" not in c] == []                # TRAPALRM drew nothing


# ---- real goblin: unit level -----------------------------------------------------------------

def make_env(tmp, redraw=None, greet=None, extra=None):
    for d in ("home", "work", "zdot"):
        (tmp / d).mkdir(exist_ok=True)
    e = {
        "HOME": str(tmp / "home"), "PATH": "%s:/usr/bin:/bin:/usr/sbin:/sbin" % GOBLIN.parent,
        "TERM": "xterm-256color", "LANG": "en_US.UTF-8", "PYTHONUTF8": "1",
        "XDG_STATE_HOME": str(tmp / "state"), "XDG_CONFIG_HOME": str(tmp / "config"),
        "XDG_DATA_HOME": str(tmp / "data"), "USELESS_FRIENDS_EVENTS": str(tmp / "events.jsonl"),
        "GIT_CEILING_DIRECTORIES": str(tmp), "ZDOTDIR": str(tmp / "zdot"),
        "BASH_SILENCE_DEPRECATION_WARNING": "1",
    }
    e.update(extra or {})
    lines = []
    if redraw is not None:
        lines.append("redraw = %s" % ("true" if redraw else "false"))
    if greet is not None:
        lines.append("greet = %s" % ("true" if greet else "false"))
    if lines:
        cfg = tmp / "config" / "prompt-goblin"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "config.toml").write_text("\n".join(lines) + "\n")
    return e


def goblin(tmp, *args, **kw):
    return subprocess.run([str(GOBLIN)] + list(args), env=make_env(tmp, **kw), cwd=str(tmp / "work"),
                          capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20)


def state_file(tmp):
    return tmp / "state" / "prompt-goblin" / "state.json"


def set_state(tmp, mood, age, **counters):
    goblin(tmp, "pet")                                            # creates the files
    st = json.loads(state_file(tmp).read_text())
    st["mood"], st["mood_age"] = mood, age
    st["counters"].update(counters)
    state_file(tmp).write_text(json.dumps(st))


def events(tmp):
    p = tmp / "events.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []


def test_prompt_mood_line_is_a_third_line_only_with_the_flag(tmp_path):
    set_state(tmp_path, "sad", 1)
    plain = goblin(tmp_path, "prompt", "--shell=zsh", "--no-cmd").stdout
    three = goblin(tmp_path, "prompt", "--shell=zsh", "--no-cmd", "--mood-line").stdout
    assert plain.count("\n") == 1 and three == plain + "\nsad"
    ok = goblin(tmp_path, "prompt", "--shell=bash", "--exit=0", "--w1=true", "--mood-line").stdout
    assert ok.count("\n") == 2 and ok.split("\n")[2] in ("sad", "ok")


def test_default_redraw_false_and_valid_only_for_booleans():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
    from prompt_goblin import state

    assert state.DEFAULT_CONFIG["redraw"] is False
    assert state._valid_config_value("redraw", True) and not state._valid_config_value("redraw", "yes")


@pytest.mark.parametrize("shell", ("zsh", "bash"))
@pytest.mark.parametrize("redraw,value", ((None, ""), (False, ""), (True, "1")))
def test_init_header_has_the_redraw_line_after_greet(tmp_path, shell, redraw, value):
    out = goblin(tmp_path, "init", shell, redraw=redraw).stdout.split("\n")
    assert out[2] == "__GOBLIN_GREET=" and out[3] == "__GOBLIN_REDRAW=" + value
    assert not out[4].startswith("__GOBLIN_")


def test_init_differs_only_by_the_redraw_line_when_off(tmp_path):
    off = goblin(tmp_path, "init", "zsh", redraw=False).stdout.split("\n")
    on = goblin(tmp_path, "init", "zsh", redraw=True).stdout.split("\n")
    assert [l for l in off if l not in on] == ["__GOBLIN_REDRAW="]
    assert [l for l in on if l not in off] == ["__GOBLIN_REDRAW=1"]
    hooks = "".join(l for l in off if "--head" in l)
    assert "${want:+--head}" in hooks                            # the zsh hook asks for the head only when baked on and wanted
    bash = "".join(l for l in goblin(tmp_path, "init", "bash", redraw=False).stdout.split("\n") if "--mood-line" in l)
    assert "${__GOBLIN_REDRAW:+--mood-line}" in bash             # the bash hook only adds it when baked on


def test_wake_makes_sad_ok_keeps_counters_and_logs_one_mood_event(tmp_path):
    set_state(tmp_path, "sad", 2, commands=7, fails=3)
    pets = json.loads(state_file(tmp_path).read_text())["counters"]["pets"]
    n = len(events(tmp_path))
    r = goblin(tmp_path, "status", "--brief", "--wake")
    st = json.loads(state_file(tmp_path).read_text())
    assert r.returncode == 0 and r.stdout.startswith("mood      ok")
    assert (st["mood"], st["mood_age"]) == ("ok", 0)
    assert (st["counters"]["commands"], st["counters"]["fails"], st["counters"]["pets"]) == (7, 3, pets)
    new = events(tmp_path)[n:]
    assert [(e["event"], e["data"]) for e in new] == [("mood", {"mood": "ok"})]


def test_wake_on_a_fresh_mood_writes_nothing(tmp_path):
    set_state(tmp_path, "ok", 0)
    before = (state_file(tmp_path).read_bytes(), state_file(tmp_path).stat().st_mtime_ns, events(tmp_path))
    r = goblin(tmp_path, "status", "--brief", "--wake")
    assert r.stdout.startswith("mood      ok")
    assert (state_file(tmp_path).read_bytes(), state_file(tmp_path).stat().st_mtime_ns, events(tmp_path)) == before


def test_wake_without_brief_or_without_wake_changes_nothing(tmp_path):
    set_state(tmp_path, "sad", 2)
    before = state_file(tmp_path).read_bytes()
    goblin(tmp_path, "status", "--brief")
    goblin(tmp_path, "status", "--wake")
    assert state_file(tmp_path).read_bytes() == before


# ---- sprites ---------------------------------------------------------------------------------

def test_sleepy_terminal_z_has_no_half_block_and_faces_are_unchanged():
    from prompt_goblin import sprites

    grid = sprites._grid("sleepy")
    for cell_row in range(4):                                     # rows 0-7 of the picture: cell rows 0-3 are y 0-7
        for x in range(13, 16):
            top, bot = grid[2 * cell_row][x], grid[2 * cell_row + 1][x]
            assert top == bot, (cell_row, x)                       # a whole cell: both halves equal
    assert {(x, y) for y in range(16) for x in range(16) if grid[y][x] == sprites.MUTE} == {
        (13, 0), (14, 0), (13, 1), (14, 1), (14, 2), (15, 2), (14, 3), (15, 3)}
    assert "sleepy" in sprites.TERMINAL_FACES
    assert sprites.FACES["sleepy"][3:] == ((13, 0, 2, 1, sprites.MUTE), (14, 1, 1, 1, sprites.MUTE),
                                          (14, 2, 2, 1, sprites.MUTE))          # the demo's own z is untouched
    for mood in ("ok", "happy", "sad", "panic", "love", "snort"):
        assert mood not in sprites.TERMINAL_FACES


# ---- real goblin in a pty --------------------------------------------------------------------

def rc_text(shell, strict):
    pre = "set -u\nset -e\n" if strict else ""
    post = "set +e\n" if strict else ""
    return "PS1='%s'\nPROMPT_EOL_MARK=''\n%seval \"$(goblin init %s)\"\n%s" % (MARK, pre, shell, post)


class Real:
    def __init__(self, tmp, shell, redraw=True, greet=False, strict=True, extra=None, dim=(24, 200)):
        self.tmp, self.shell = tmp, shell
        self.env = make_env(tmp, redraw, greet, extra)
        self.rc = tmp / ("zdot/.zshrc" if shell == "zsh" else "bashrc")
        self.rc.write_text(rc_text(shell, strict))
        if shell == "zsh":
            self.cmd, self.argv = shutil.which("zsh"), ["-d", "-i"]
        else:
            self.cmd, self.argv = BASH, ["--noprofile", "--rcfile", str(self.rc), "-i"]
        self.child = pexpect.spawn(self.cmd, self.argv, env=self.env, cwd=str(tmp / "work"),
                                   encoding="utf-8", dimensions=dim, timeout=20)
        self.child.delaybeforesend = 0.02
        self.child.expect_exact(MARK)
        self.first = self.child.before

    def cmd_out(self, line):
        """Send a line; the output up to the next prompt (the picture, if any, comes just before it)."""
        self.child.sendline(line)
        self.child.expect_exact(MARK)
        return self.child.before

    def enter(self):
        self.child.send("\r")
        self.child.expect_exact(MARK)
        return self.child.before

    def close(self):
        try:
            self.child.sendline("exit")
            self.child.expect(pexpect.EOF, timeout=5)
        except Exception:
            pass
        self.child.close(force=True)


def pics(out, mood=None):
    return out.count(PIC if mood is None else PIC + mood)


def leftovers(tmp):
    r = subprocess.run(["pgrep", "-f", str(tmp)], capture_output=True, text=True)
    return [p for p in r.stdout.split() if p != str(os.getpid())]


@pytest.mark.parametrize("shell", PRINTED)
def test_real_flow(tmp_path, shell):
    t = Real(tmp_path, shell)
    try:
        assert pics(t.first) == 0                                  # first prompt: no picture
        assert pics(t.cmd_out("false"), "sad") == 1                # fail: sad picture once
        assert pics(t.cmd_out("false")) == 0                       # still sad: none
        assert pics(t.enter()) == 0                                # empty Enter: none
        seen = [pics(t.cmd_out("true")) for _ in range(4)]         # decay back to ok: one picture in all
        assert sum(seen) == 1
        assert pics(t.cmd_out("goblin pet"), "love") == 1          # pet: love
        assert pics(t.enter()) == 0
        again = "source %s" % t.rc
        assert pics(t.cmd_out(again)) == 0                         # re-load: nothing
        nested = "zsh -d -i" if shell == "zsh" else "%s --noprofile --rcfile %s -i" % (t.cmd, t.rc)
        t.child.sendline(nested)
        t.child.expect_exact(MARK)
        assert pics(t.child.before) == 0                           # nested shell: nothing
        t.child.sendline("exit")
        t.child.expect_exact(MARK)
        assert pics(t.child.before) == 0
        t.child.sendline("exec %s" % nested)
        t.child.expect_exact(MARK)
        assert pics(t.child.before) == 0                           # exec: nothing
    finally:
        t.close()
    assert leftovers(tmp_path) == []


@pytest.mark.parametrize("shell", PRINTED)
def test_real_second_terminal_sees_the_change_on_its_next_command(tmp_path, shell):
    a = Real(tmp_path, shell)
    try:
        b = Real(tmp_path, shell)
        try:
            assert pics(a.cmd_out("false"), "sad") == 1
            assert pics(b.cmd_out("true"), "sad") == 1             # b's seed was ok; sad is new for it
        finally:
            b.close()
    finally:
        a.close()
    assert leftovers(tmp_path) == []


@pytest.mark.parametrize("shell", SHELLS)
def test_real_redraw_off_draws_nothing(tmp_path, shell):
    t = Real(tmp_path, shell, redraw=False)
    try:
        assert pics(t.cmd_out("false")) == 0 and pics(t.cmd_out("true")) == 0
    finally:
        t.close()


@pytest.mark.parametrize("shell", SHELLS)
def test_real_new_terminal_greets_ok_after_a_stored_sad(tmp_path, shell):
    set_state(tmp_path, "sad", 2)
    t = Real(tmp_path, shell, redraw=True, greet=True)
    try:
        assert pics(t.first, "ok") == 1 and pics(t.first, "sad") == 0     # one greeting, fresh mood
        if shell == "zsh":                     # T31: the moving greeting redraws until the first command,
            t.cmd_out("true")                  # and Enter prints the prompt twice: take the second one too
            t.child.expect_exact(MARK)
        assert pics(t.cmd_out("true")) == 0                               # the seed was ok: nothing to redraw
    finally:
        t.close()
    assert json.loads(state_file(tmp_path).read_text())["mood"] == "ok"
    assert leftovers(tmp_path) == []
