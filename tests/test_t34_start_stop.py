"""T34: `autostart = false` and `goblin start` / `goblin stop` (zsh and bash), design-t34.

Real zsh and bash in a pty with the real goblin (isolated HOME/ZDOTDIR/XDG_*/events file; no user rc). A state snapshot
(`__snap`, defined in the rc before anything of ours) is compared before start and after stop. Commands are sent as
`cmd; echo DONE$((1+1))` and the shell is read until DONE2, so the goblin's own redraws never end a wait early.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time

import pytest

from goblin_bin import GOBLIN
from test_t29_redraw import make_env, set_state

pexpect = pytest.importorskip("pexpect")
ZSH = shutil.which("zsh")
BASH = os.environ.get("GOBLIN_TEST_BASH") or shutil.which("bash")

SNAP_ZSH = r'''
__snap() { emulate -L zsh; {
  print -r -- "PROMPT=[$PROMPT]"; print -r -- "RPROMPT=[$RPROMPT]"
  print -r -- "precmd=${precmd_functions[*]}"; print -r -- "preexec=${preexec_functions[*]}"; print -r -- "zshexit=${zshexit_functions[*]}"
  print -r -- "TMOUT=${TMOUT-unset} trapalrm=${+functions[TRAPALRM]} trapint=${+functions[TRAPINT]}"
  print -r -- "env=$(env | grep '^GOBLIN_' | sort | tr '\n' ' ')"
  print -r -- "widgets=${widgets[accept-line]} ${widgets[send-break]}"
  print -r -- "hooks=$(zstyle -L 'zle-*' widgets 2>/dev/null | tr '\n' ' ')"
  print -r -- "funcs=${(j: :)${(k)functions[(I)__goblin*]}}"
  print -r -- "params=${(j: :)${(k)parameters[(I)__(goblin|GOBLIN)*]}}"
  print -r -- "kids=$(pgrep -P $$ | wc -l)"
} > "$ZDOTDIR/snap.$1"; }
'''

SNAP_BASH = r'''
__snap() { {
  echo "PS1=[$PS1]"
  echo "precmd=${precmd_functions[*]-}"; echo "preexec=${preexec_functions[*]-}"
  echo "env=$(env | grep '^GOBLIN_' | sort | tr '\n' ' ')"
  echo "funcs=$(declare -F | awk '{print $3}' | grep '^__goblin' | tr '\n' ' ')"
  echo "vars=$(compgen -A variable __goblin_ | tr '\n' ' ')$(compgen -A variable __GOBLIN_ | tr '\n' ' ')"
  echo "im=$(declare -f __bp_interactive_mode 2>/dev/null | grep -c goblin)"
} > "$ZDOTDIR/snap.$1"; }
'''


class Sh:
    def __init__(self, tmp, shell="zsh", autostart=False, rc="", redraw=True, greet=False, mood="panic", rows=30, cols=100,
                 init=True, command_init=False):
        self.tmp, self.shell = tmp, shell
        env = make_env(tmp)
        cfg = tmp / "config" / "prompt-goblin"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "config.toml").write_text("autostart = %s\nredraw = %s\ngreet = %s\n" % (
            "true" if autostart else "false", "true" if redraw else "false", "true" if greet else "false"))
        set_state(tmp, mood, 0)
        (tmp / "work").mkdir(exist_ok=True)
        init = 'eval "$(%sgoblin init %s)"' % ("command " if command_init else "", shell) if init else ""
        if shell == "zsh":
            text = "PS1='PGMARK> '\nPROMPT_EOL_MARK=''\n%s\n%s\n%s\n" % (SNAP_ZSH, rc, init)
            self.rcfile = tmp / "zdot" / ".zshrc"
            self.rcfile.write_text(text)
            self.child = pexpect.spawn(ZSH, ["-d", "-i"], env=env, cwd=str(tmp / "work"), encoding="utf-8",
                                       dimensions=(rows, cols), timeout=20)
        else:
            env["BASH_SILENCE_DEPRECATION_WARNING"] = "1"
            text = "PS1='PGMARK> '\n%s\n%s\n%s\n" % (SNAP_BASH, rc, init)
            self.rcfile = tmp / "bashrc"
            self.rcfile.write_text(text)
            self.child = pexpect.spawn(BASH, ["--noprofile", "--rcfile", str(self.rcfile), "-i"], env=env,
                                       cwd=str(tmp / "work"), encoding="utf-8", dimensions=(rows, cols), timeout=20)
        self.child.delaybeforesend = 0.0
        self.n = 0
        self.run("true")

    def run(self, cmd, timeout=15):
        """Run one command line; return its output (up to the DONE marker)."""
        self.n += 1
        self.child.sendline("%s; echo DONE%d$((1+1))" % (cmd, self.n))
        self.child.expect_exact("DONE%d2" % self.n, timeout=timeout)
        out = self.child.before
        return out

    def snap(self, name):
        self.run("__snap %s" % name)
        return (self.tmp / "zdot" / ("snap." + name)).read_text() if self.shell == "zsh" else \
            (self.tmp / "zdot" / ("snap." + name)).read_text()

    def burst(self, secs=1.2):
        """Bytes the shell prints while idle (a moving goblin redraws; a shell without it is silent)."""
        end, total = time.time() + secs, 0
        while time.time() < end:
            try:
                total += len(self.child.read_nonblocking(65536, timeout=0.05))
            except pexpect.TIMEOUT:
                pass
        return total

    def close(self):
        try:
            self.child.sendline("exit")
            self.child.expect(pexpect.EOF, timeout=5)
        except Exception:
            pass
        self.child.close(force=True)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
        left = subprocess.run(["pgrep", "-P", str(self.child.pid)], capture_output=True, text=True).stdout.split()
        assert not left, "children left behind"


zsh_only = pytest.mark.skipif(ZSH is None, reason="zsh missing")
bash_only = pytest.mark.skipif(BASH is None, reason="bash missing")


def diff(a, b):
    """Differing lines; bash-preexec itself cannot be unloaded, so its own `precmd`/`preexec` entries do not count."""
    def clean(t):
        return [l.replace("=precmd", "=").replace("=preexec", "=") if l.startswith(("precmd=", "preexec=")) else l
                for l in t.split("\n")]
    return [(x, y) for x, y in zip(clean(a), clean(b)) if x != y]


def goblin(tmp, *args, autostart=None):
    env = make_env(tmp)
    if autostart is not None:
        cfg = tmp / "config" / "prompt-goblin"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "config.toml").write_text("autostart = %s\n" % ("true" if autostart else "false"))
    return subprocess.run([str(GOBLIN)] + list(args), env=env, cwd=str(tmp), capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=20)


# ---- the program ---------------------------------------------------------------------------------

@pytest.mark.parametrize("shell", ["zsh", "bash"])
def test_init_with_autostart_false_prints_only_the_function(tmp_path, shell):
    out = goblin(tmp_path, "init", shell, autostart=False).stdout
    assert "goblin()" in out and "__goblin" not in out.replace("__goblin_unload", "") and "__GOBLIN_" not in out
    assert "bash_preexec" not in out and "TMOUT" not in out and "TRAPALRM" not in out
    full = goblin(tmp_path, "init", shell, autostart=True).stdout
    assert "__goblin_precmd" in full and "goblin()" in full and "__GOBLIN_REDRAW" in full      # unchanged, plus the function
    forced = goblin(tmp_path, "init", shell, "--start", autostart=False).stdout
    assert "__goblin_precmd" in forced                                  # --start ignores autostart


def test_start_and_stop_without_the_shell_function_give_a_hint_and_exit_1(tmp_path):
    for word in ("start", "stop"):
        r = goblin(tmp_path, word)
        assert r.returncode == 1 and r.stdout == "" and "goblin init" in r.stderr and "\n" == r.stderr[-1]
        assert r.stderr.count("\n") == 1
    h = goblin(tmp_path, "--help").stdout
    assert "start" in h and "stop" in h


def test_doctor_says_off_on_purpose_when_not_started(tmp_path):
    out = goblin(tmp_path, "doctor", autostart=False).stdout
    rows = {l.split()[1]: l.split()[0] for l in out.splitlines() if len(l.split()) > 1}
    assert rows["hook"] == "ok" and rows["hook-shell"] == "ok" and rows["tmout"] == "ok"
    assert "goblin start" in out
    assert goblin(tmp_path, "doctor", autostart=True).stdout.count("fail  hook  ") == 1       # a real missing hook still fails


def test_autostart_key_is_a_boolean_in_the_config_cache(tmp_path):
    goblin(tmp_path, "init", "zsh", autostart=False)
    import json
    cache = json.loads((tmp_path / "state" / "prompt-goblin" / "config.cache.json").read_text())
    assert cache["autostart"] is False
    (tmp_path / "config" / "prompt-goblin" / "config.toml").write_text('autostart = "no"\n')
    assert "__goblin_precmd" in goblin(tmp_path, "init", "zsh").stdout            # a bad value means the default: true


# ---- zsh -----------------------------------------------------------------------------------------

@zsh_only
def test_zsh_nothing_loaded_start_stop_three_times_and_passthrough(tmp_path):
    # the user's own hooks and widgets, to see that they survive
    rc = ("zmodload zsh/zle zsh/zleparameter\nautoload -Uz add-zsh-hook\n"
          "__upre() { print -r -- PRE >> \"$ZDOTDIR/user.log\" }; add-zsh-hook precmd __upre\n"
          "__ua() { print -r -- ACC >> \"$ZDOTDIR/user.log\"; zle .accept-line }; zle -N accept-line __ua\n"
          "RPROMPT='[user-r]'")
    base = tmp_path / "base"
    base.mkdir()
    with Sh(base, rc=rc, init=False) as ref:                           # a shell that never saw us
        reference = ref.snap("ref")
    with Sh(tmp_path, rc=rc) as sh:
        before = sh.snap("before")
        assert diff(reference, before) == [], diff(reference, before)    # autostart = false: the same as a shell without us
        assert "PROMPT=[PGMARK> ]" in before and "env=" in before and "GOBLIN_HOOK" not in before
        assert "funcs=" in before and "__goblin" not in before.split("funcs=")[1].split("\n")[0]
        assert sh.burst(1.0) < 250                                       # silent: nothing moves
        for round_ in range(3):                                         # start -> stop three times
            set_state(tmp_path, "panic", 0)                             # a mood that moves fast
            out = sh.run("goblin start")
            assert "on" in out and "already" not in out
            sh.run("true")
            assert sh.burst(1.2) > 400, round_                          # a moving goblin redraws the prompt
            during = sh.snap("during")
            assert "GOBLIN_HOOK=1" in during and "__goblin_precmd" in during.split("precmd=")[1].split("\n")[0]
            assert "already on" in sh.run("goblin start")               # nothing loaded twice
            out = sh.run("goblin stop")
            assert "off" in out
            sh.run("true")
            assert sh.burst(1.0) < 250, round_                           # nothing moves again
            after = sh.snap("after")
            assert diff(before, after) == [], diff(before, after)       # the same state as before the first start
        assert "already off" in sh.run("goblin stop")
        sh.run("source %s" % sh.rcfile)                                 # a re-source with autostart = false: still off
        assert diff(before, sh.snap("resourced")) == []
        sh.run("goblin start")
        sh.run("source %s" % sh.rcfile)                                 # ... and a running goblin is not switched off
        sh.run("true")
        assert "GOBLIN_HOOK=1" in sh.snap("running")
        assert sh.burst(1.2) > 400
        sh.run("goblin stop")
        sh.run("true")
        assert diff(before, sh.snap("last")) == []
        # the user's own widget and precmd hook ran for every command all the way
        log = (tmp_path / "zdot" / "user.log").read_text().split()
        assert log.count("ACC") >= 20 and log.count("PRE") >= 20
        # exit status and arguments pass through
        out = sh.run("goblin status --brief")
        assert "mood" in out
        via_function = sh.run("goblin definitely-not-a-command >/dev/null 2>&1; echo F$(( $? + 100 ))")
        via_program = sh.run("command goblin definitely-not-a-command >/dev/null 2>&1; echo P$(( $? + 100 ))")
        sh.run("false")
        assert "100" in via_function and "100" in via_program         # the program's status, passed on
        assert "mood" in sh.run("goblin status --brief 2>&1")


@zsh_only
def test_zsh_after_stop_ctrl_c_enter_ctrl_r_and_a_plugin_on_top(tmp_path):
    rc = ("zmodload zsh/zle zsh/zleparameter\n"
          "__pa() { zle plg-orig-accept-line }\n")
    with Sh(tmp_path, rc=rc) as sh:
        sh.run("goblin start")
        sh.run("true")
        sh.run("goblin stop")
        sh.run("print -s 'echo from-history'")
        sh.run("true")
        c = sh.child
        c.send("echo half")                                             # Ctrl-C at the prompt: a new prompt, a working shell
        time.sleep(0.2)
        c.send("\x03")
        time.sleep(0.4)
        assert sh.run("echo alive") is not None
        c.send("\x12from")                                              # Ctrl-R: the search shows
        c.expect_exact("i-search", timeout=5)
        c.send("\x07")
        time.sleep(0.2)
        c.send("\x15")
        assert "alive" in sh.run("echo alive")
        # a plugin wraps accept-line on top of us while the goblin runs: stop leaves a pass-through, Enter still works
        sh.run("goblin start")
        sh.run("true")
        sh.run("zle -A accept-line plg-orig-accept-line; zle -N accept-line __pa")
        sh.run("goblin stop")
        assert "alive" in sh.run("echo alive")
        assert "alive" in sh.run("echo alive")
        assert sh.burst(1.0) < 250


@zsh_only
def test_zsh_alias_called_goblin_and_strict_options_do_not_break_the_stub(tmp_path):
    rc = "alias goblin='echo ALIAS'\nsetopt ksharrays shwordsplit\nset -u\n"
    with Sh(tmp_path, rc=rc, command_init=True) as sh:
        assert "ALIAS" not in sh.run("goblin status --brief")           # the alias was removed, the function answers
        sh.run("goblin start")
        sh.run("true")
        assert sh.burst(1.2) > 400
        sh.run("goblin stop")
        sh.run("true")
        assert sh.burst(1.0) < 250
        assert "PROMPT=[PGMARK> ]" in sh.snap("x")


@zsh_only
def test_zsh_autostart_true_is_unchanged_and_stop_start_work_there_too(tmp_path):
    with Sh(tmp_path, autostart=True) as sh:
        assert sh.burst(1.2) > 400                                      # on from the first prompt
        assert "GOBLIN_HOOK=1" in sh.snap("on")
        assert "already on" in sh.run("goblin start")
        sh.run("goblin stop")
        sh.run("true")
        assert sh.burst(1.0) < 250 and "GOBLIN_HOOK" not in sh.snap("off")
        sh.run("goblin start")
        sh.run("true")
        assert sh.burst(1.2) > 400


@zsh_only
def test_zsh_start_keeps_the_idle_timer_with_its_trap_and_stop_takes_both(tmp_path):
    # TMOUT without TRAPALRM logs the shell out, so `goblin start` must never leave the one without the other
    with Sh(tmp_path) as sh:
        sh.run("goblin start")
        sh.run("true")
        on = sh.snap("on")
        assert "TMOUT=600 trapalrm=1" in on, on
        sh.run("unfunction TRAPALRM")                                   # the trap gets lost: our TMOUT goes too
        sh.run("true")
        assert "TMOUT=unset trapalrm=0" in sh.snap("lost")
        sh.run("goblin stop")
        sh.run("goblin start")
        sh.run("true")
        sh.run("goblin stop")
        assert "TMOUT=unset trapalrm=0" in sh.snap("off")


@pytest.mark.parametrize("shell", [pytest.param("zsh", marks=zsh_only), pytest.param("bash", marks=bash_only)])
def test_start_works_in_a_shell_started_from_one_with_the_goblin_on(tmp_path, shell):
    # GOBLIN_HOOK is exported: a nested shell inherits it, but not the goblin
    with Sh(tmp_path, shell=shell) as sh:
        sh.run("goblin start")
        sh.run("true")
        sh.child.sendline("'%s' -d -i" % ZSH if shell == "zsh" else "'%s' --noprofile --rcfile '%s' -i" % (BASH, sh.rcfile))
        time.sleep(1.0)                                                 # the nested shell reads the same rc file
        assert "GOBLIN_HOOK" not in sh.snap("nested")
        assert "already" not in sh.run("goblin start")
        sh.run("true")
        assert "__goblin_precmd" in sh.snap("nested_on")
        assert "off in this shell" in sh.run("goblin stop")
        sh.child.sendline("exit")
        assert "already on" in sh.run("goblin start")                   # the outer goblin is still there


# ---- bash ----------------------------------------------------------------------------------------

@bash_only
def test_bash_nothing_loaded_start_stop_and_start_again(tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    with Sh(base, shell="bash", init=False) as ref:
        reference = ref.snap("ref")
    with Sh(tmp_path, shell="bash") as sh:
        before = sh.snap("before")
        assert diff(reference, before) == [], diff(reference, before)
        assert "GOBLIN_HOOK" not in before and "__goblin" not in before.split("funcs=")[1].split("\n")[0]
        for round_ in range(2):
            assert "already" not in sh.run("goblin start")
            sh.run("true")
            sh.run("true")
            during = sh.snap("during")
            assert "GOBLIN_HOOK=1" in during and "__goblin_precmd" in during, round_
            assert "already on" in sh.run("goblin start")
            assert "off" in sh.run("goblin stop")
            sh.run("true")
            after = sh.snap("after")
            assert diff(before, after) == [], diff(before, after)
        assert "already off" in sh.run("goblin stop")
        assert "mood" in sh.run("goblin status --brief")


@bash_only
def test_bash_autostart_true_unchanged(tmp_path):
    with Sh(tmp_path, shell="bash", autostart=True) as sh:
        assert "GOBLIN_HOOK=1" in sh.snap("on")
        sh.run("goblin stop")
        assert "GOBLIN_HOOK" not in sh.snap("off")
        sh.run("goblin start")
        assert "GOBLIN_HOOK=1" in sh.snap("on2")
