"""T28a: `goblin status --brief`, the `greet` key, the init header line and the once-per-terminal greeting.

Real zsh and bash in a pty with the real goblin. Isolated HOME/XDG/USELESS_FRIENDS_EVENTS; the shells read
only the rc file written here (zsh -d, bash --noprofile --rcfile). Tests wait for text, not time; every
child is exited or killed and reaped in a finally block.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from goblin_bin import GOBLIN, bash_bins

pexpect = pytest.importorskip("pexpect")

MARK = "PGMARK> "
GREET = "counters  commands="          # the second line of the greeting
SHELLS = [("zsh", None)] + [("bash", b) for b in bash_bins()]
IDS = ["zsh"] + ["bash" if b is None else "bash-bin" for _s, b in SHELLS[1:]]


def make_env(tmp, greet=True, extra=None):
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
    if greet is not None:
        cfg = tmp / "config" / "prompt-goblin"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "config.toml").write_text("greet = %s\n" % ("true" if greet else "false"))
    return e


def rc_text(shell):
    return "PS1='%s'\nPROMPT_EOL_MARK=''\neval \"$(goblin init %s)\"\n" % (MARK, shell)


class Term:
    def __init__(self, tmp, shell, bash=None, greet=True, extra=None, dim=(24, 200)):
        self.tmp, self.shell = tmp, shell
        self.env = make_env(tmp, greet, extra)
        self.rc = tmp / ("zdot/.zshrc" if shell == "zsh" else "bashrc")
        self.rc.write_text(rc_text(shell))
        if shell == "zsh":
            self.cmd, self.argv = shutil.which("zsh"), ["-d", "-i"]
        else:
            self.cmd = bash or shutil.which("bash")
            self.argv = ["--noprofile", "--rcfile", str(self.rc), "-i"]
        self.child = pexpect.spawn(self.cmd, self.argv, env=self.env, cwd=str(tmp / "work"),
                                   encoding="utf-8", dimensions=dim, timeout=20)
        self.child.delaybeforesend = 0.02
        self.first = self.prompt()

    def prompt(self):
        self.child.expect_exact(MARK)
        return self.child.before

    def run(self, line):
        """Send a line that ends by printing a marker built by the shell; return the output up to the prompt."""
        self.child.sendline(line + "; echo ED$((1+1))")
        self.child.expect_exact("ED2")
        return self.prompt_after()

    def prompt_after(self):
        before = self.child.before
        self.child.expect_exact(MARK)
        return before + self.child.before

    def close(self):
        try:
            self.child.sendline("exit")
            self.child.expect(pexpect.EOF, timeout=5)
        except Exception:
            pass
        self.child.close(force=True)


def term(tmp, shell, bash=None, **kw):
    return Term(tmp, shell, bash, **kw)


def pgrep_leftovers(tmp):
    r = subprocess.run(["pgrep", "-f", str(tmp)], capture_output=True, text=True)
    return [p for p in r.stdout.split() if p != str(os.getpid())]


@pytest.mark.parametrize("shell,bash", SHELLS, ids=IDS)
def test_greets_once_then_silent(tmp_path, shell, bash):
    t = term(tmp_path, shell, bash)
    try:
        assert t.first.count(GREET) == 1
        assert "mood      " in t.first
        assert t.first.count("\n") >= 8                       # the 8-row pixel goblin
        t.run("true")                                          # T31: in zsh the first greeting moves (redraws) until here
        again = "source %s" % t.rc
        assert GREET not in t.run(again)                      # same shell, loaded again
        t.child.sendline("exec %s" % ("zsh -d -i" if shell == "zsh" else "%s --noprofile --rcfile %s -i" % (t.cmd, t.rc)))
        assert GREET not in t.prompt()                         # the new shell's first prompt
        t.child.sendline("echo NS$((1+1))")                    # the exec'ed shell is alive and quiet
        t.child.expect_exact("NS2")
        t.prompt()
        nested = "zsh -d -i" if shell == "zsh" else "%s --noprofile --rcfile %s -i" % (t.cmd, t.rc)
        t.child.sendline(nested)
        t.child.sendline("echo IN$((1+1))")
        t.child.expect_exact("IN2")
        seen = t.child.before
        t.prompt()
        assert GREET not in seen + t.child.before
        t.child.sendline("exit")                                # leave the nested shell
        t.child.sendline("echo OUT$((1+1))")
        t.child.expect_exact("OUT2")
    finally:
        t.close()
    assert pgrep_leftovers(tmp_path) == []


@pytest.mark.parametrize("shell,bash", SHELLS, ids=IDS)
def test_other_terminal_greets(tmp_path, shell, bash):
    t = term(tmp_path, shell, bash, extra={"GOBLIN_GREETED_TTY": "/dev/ttyNOPE"})
    try:
        assert t.first.count(GREET) == 1
    finally:
        t.close()


@pytest.mark.parametrize("shell,bash", SHELLS, ids=IDS)
@pytest.mark.parametrize("greet", (None, False))
def test_greet_off_is_silent(tmp_path, shell, bash, greet):
    t = term(tmp_path, shell, bash, greet=greet)
    try:
        assert GREET not in t.first
    finally:
        t.close()


@pytest.mark.parametrize("shell,bash", SHELLS, ids=IDS)
def test_not_a_terminal_is_silent(tmp_path, shell, bash):
    t = term(tmp_path, shell, bash)
    try:
        sh = "zsh -d -i" if shell == "zsh" else "%s --noprofile --norc -i" % t.cmd
        ev = 'eval "$(goblin init %s)"' % shell
        # control: the same command with a terminal as stdout greets (and a fresh terminal name is needed)
        out = t.run("env -u GOBLIN_GREETED_TTY %s -c '%s'" % (sh, ev))
        assert GREET in out
        piped = t.run("env -u GOBLIN_GREETED_TTY %s -c '%s' | cat" % (sh, ev))
        assert GREET not in piped
        plain = t.run("env -u GOBLIN_GREETED_TTY %s -c '%s'" % (shell if bash is None else t.cmd, ev))
        assert GREET not in plain                              # not interactive
    finally:
        t.close()


@pytest.mark.parametrize("shell,bash", SHELLS, ids=IDS)
def test_narrow_window_shows_the_text_face(tmp_path, shell, bash):
    t = term(tmp_path, shell, bash, dim=(24, 40))
    try:
        lines = [l for l in t.first.replace("\r", "").split("\n") if "mood      " in l or "counters  " in l]
        assert t.first.count("\n") <= 3                          # no pixel rows
        assert len(lines) == 2 and "mood      " in lines[0] and "counters  " in lines[1]
        assert len(lines[0]) > len("mood      ok (age 0)")    # the face is on the mood line
    finally:
        t.close()


@pytest.mark.parametrize("shell,bash", SHELLS, ids=IDS)
def test_no_color_shows_the_text_face(tmp_path, shell, bash):
    t = term(tmp_path, shell, bash, extra={"NO_COLOR": "1"})
    try:
        assert t.first.count("\n") <= 3 and "mood      " in t.first and GREET in t.first
    finally:
        t.close()


# ---- unit level -------------------------------------------------------------------------------

def goblin(tmp, *args, greet=None):
    env = make_env(tmp, greet)
    return subprocess.run([str(GOBLIN)] + list(args), env=env, cwd=str(tmp / "work"), capture_output=True,
                          text=True, stdin=subprocess.DEVNULL, timeout=20)


def snapshot(tmp):
    return sorted((str(p.relative_to(tmp)), p.stat().st_size, p.stat().st_mtime_ns)
                  for p in tmp.rglob("*") if p.is_file())


def test_default_config_has_greet_false():
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
    from prompt_goblin import state

    assert state.DEFAULT_CONFIG["greet"] is False
    assert state._valid_config_value("greet", True) and not state._valid_config_value("greet", "yes")


@pytest.mark.parametrize("shell", ("zsh", "bash"))
@pytest.mark.parametrize("greet,value", ((None, ""), (False, ""), (True, "1")))
def test_init_header_line(tmp_path, shell, greet, value):
    out = goblin(tmp_path, "init", shell, greet=greet).stdout.split("\n")
    assert out[0].startswith("__GOBLIN_IDLE_S=")
    assert out[1] == "__GOBLIN_PLACEMENT=${GOBLIN_PLACEMENT:-default}"
    assert out[2] == "__GOBLIN_GREET=" + value
    assert out[3] == "__GOBLIN_REDRAW="                         # T29: the fourth header line
    assert not out[4].startswith("__GOBLIN_")


def test_init_differs_only_by_the_greet_line_when_off(tmp_path):
    off = goblin(tmp_path, "init", "zsh", greet=False).stdout.split("\n")
    on = goblin(tmp_path, "init", "zsh", greet=True).stdout.split("\n")
    assert [l for l in off if l not in on] == ["__GOBLIN_GREET="]
    assert [l for l in on if l not in off] == ["__GOBLIN_GREET=1"]


def test_brief_is_the_first_two_lines_piped(tmp_path):
    goblin(tmp_path, "pet")
    full = goblin(tmp_path, "status").stdout.split("\n")
    brief = goblin(tmp_path, "status", "--brief").stdout
    assert brief == "\n".join(full[:2]) + "\n"
    assert brief.startswith("mood      ") and "counters  " in brief and "last events" not in brief


def test_brief_equals_the_top_of_status_on_a_terminal(tmp_path):
    env = make_env(tmp_path, None)

    def run(*args):
        c = pexpect.spawn(str(GOBLIN), ["status"] + list(args), env=env, cwd=str(tmp_path / "work"),
                          encoding="utf-8", dimensions=(40, 120), timeout=20)
        try:
            out = c.read()
        finally:
            c.close(force=True)
        return out.replace("\r", "").split("\n")

    full, brief = run(), run("--brief")
    brief = brief[:-1] if brief and brief[-1] == "" else brief
    assert len(brief) == 8 and full[:8] == brief and "last events" in "\n".join(full)


def test_brief_writes_nothing(tmp_path):
    goblin(tmp_path, "init", "zsh", greet=True)                  # creates the config cache
    goblin(tmp_path, "pet")                                      # creates the state file
    before = snapshot(tmp_path)
    r = goblin(tmp_path, "status", "--brief", greet=None)
    assert r.returncode == 0 and r.stdout
    assert snapshot(tmp_path) == before


def test_greeting_writes_nothing_in_a_new_terminal(tmp_path):
    goblin(tmp_path, "init", "zsh", greet=True)
    goblin(tmp_path, "pet")
    before = snapshot(tmp_path)
    env = make_env(tmp_path, None)
    c = pexpect.spawn(str(GOBLIN), ["status", "--brief"], env=env, cwd=str(tmp_path / "work"),
                      encoding="utf-8", dimensions=(24, 200), timeout=20)
    try:
        assert GREET in c.read()
    finally:
        c.close(force=True)
    assert snapshot(tmp_path) == before
