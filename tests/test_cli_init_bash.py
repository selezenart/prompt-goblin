"""`goblin init bash` must be safe to eval from .bashrc (design 6.2 wrapper)."""
import os
import subprocess
import sys
from pathlib import Path

import pexpect
import pytest

ROOT = Path(__file__).resolve().parent.parent
GOBLIN = Path(sys.executable).parent / "goblin"
assert GOBLIN.exists(), "goblin console script missing next to %s: run `pip install -e .`" % sys.executable
BASH = os.environ.get("GOBLIN_TEST_BASH") or "bash"


def _env(tmp):
    home = tmp / "home"
    home.mkdir()
    return {
        "HOME": str(home), "TERM": "dumb", "LANG": "en_US.UTF-8",
        "PATH": str(GOBLIN.parent) + ":/usr/bin:/bin:/usr/sbin:/sbin",
        "XDG_STATE_HOME": str(tmp / "state"), "XDG_CONFIG_HOME": str(tmp / "config"),
        "XDG_DATA_HOME": str(tmp / "data"), "GIT_CEILING_DIRECTORIES": str(tmp),
    }


def _session(tmp, rc):
    env = _env(tmp)
    rcf = tmp / "bashrc"
    rcf.write_text("PS1='PGMARK> '\n" + rc)
    work = tmp / "work"
    work.mkdir()
    ch = pexpect.spawn(BASH, ["--noprofile", "--rcfile", str(rcf), "-i"], env=env,
                       cwd=str(work), encoding="utf-8", timeout=15, dimensions=(24, 200))
    ch.expect_exact("PGMARK> ")
    return ch


def _run(ch, line):
    """Run `line` (its output must be wrapped in [[...]]) and return the text between."""
    ch.sendline(line)
    ch.expect(r"\[\[([^$]*?)\]\]")
    out = ch.match.group(1)
    ch.expect_exact("PGMARK> ")
    return out


def test_emitted_script_is_valid_bash(tmp_path):
    out = subprocess.run([str(GOBLIN), "init", "bash"], env=_env(tmp_path), capture_output=True,
                         text=True, check=True).stdout
    f = tmp_path / "init.sh"
    f.write_text(out)
    r = subprocess.run([BASH, "-n", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_line_after_eval_still_runs_and_segment_appears(tmp_path):
    ch = _session(tmp_path, 'eval "$(goblin init bash)"\nAFTER_EVAL=ran\n')
    try:
        _run(ch, "true; echo \"[[$((1+1))]]\"")
        out = _run(ch, 'echo "[[after=$AFTER_EVAL seg={$GOBLIN_SEGMENT} hook=$GOBLIN_HOOK]]"')
        assert "after=ran" in out
        assert "hook=1" in out
        assert "seg={}" not in out
        assert "gone" in _run(ch, "type -t __goblin_init >/dev/null || echo '[[gone]]'")
    finally:
        ch.close(force=True)


def test_user_loaded_preexec_not_loaded_twice(tmp_path):
    pre = ROOT / "src" / "prompt_goblin" / "hooks" / "bash-preexec.sh"
    rc = ('source "%s"\neval "$(goblin init bash)"\nAFTER_EVAL=ran\n' % pre)
    ch = _session(tmp_path, rc)
    try:
        _run(ch, "true; echo \"[[$((1+1))]]\"")
        assert "after=ran" in _run(ch, 'echo "[[after=$AFTER_EVAL]]"')
        # one bash-preexec: its precmd runner is registered once in PROMPT_COMMAND
        pc = _run(ch, 'echo "[[n=$(echo "$PROMPT_COMMAND" | grep -o __bp_precmd_invoke_cmd | wc -l | tr -d " ")]]"')
        assert pc == "n=1"
        assert "hook=1" in _run(ch, 'echo "[[hook=$GOBLIN_HOOK]]"')
    finally:
        ch.close(force=True)


def test_histcontrol_set_after_eval_survives_prompts(tmp_path):
    ch = _session(tmp_path, 'eval "$(goblin init bash)"\nHISTCONTROL=ignoreboth\n')
    try:
        for _ in range(3):
            _run(ch, "true; echo \"[[$((1+1))]]\"")
        assert _run(ch, 'echo "[[HC=$HISTCONTROL]]"') == "HC=ignoreboth"
    finally:
        ch.close(force=True)


def test_histcontrol_never_changed_by_init(tmp_path):
    ch = _session(tmp_path, 'HISTCONTROL=ignorespace:erasedups\neval "$(goblin init bash)"\n')
    try:
        for _ in range(3):
            _run(ch, "true; echo \"[[$((1+1))]]\"")
        assert _run(ch, 'echo "[[HC=$HISTCONTROL]]"') == "HC=ignorespace:erasedups"
        assert "unset" in _run(ch, 'unset HISTCONTROL; true; echo "[[${HISTCONTROL-unset}]]"')
    finally:
        ch.close(force=True)


def test_leading_space_command_never_reaches_goblin_argv_with_init(tmp_path):
    wrap = tmp_path / "wbin"
    wrap.mkdir()
    g = wrap / "goblin"
    g.write_text('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s/argv.log"\nexec "%s" "$@"\n' % (tmp_path, GOBLIN))
    g.chmod(0o755)
    rc = 'PATH="%s:$PATH"\neval "$(goblin init bash)"\nHISTCONTROL=ignoreboth\n' % wrap
    ch = _session(tmp_path, rc)
    try:
        for line in ("printenv HOME >/dev/null", "printenv PATH >/dev/null", " echo LEAKword", "echo done"):
            ch.sendline(line)
            ch.expect_exact("PGMARK> ")
    finally:
        ch.close(force=True)
    import time
    time.sleep(0.5)
    log = (tmp_path / "argv.log").read_text()
    assert "LEAK" not in log
    # the leading-space command must not repeat the previous command's words
    assert sum(1 for l in log.splitlines() if l.startswith("record") and "--w1=printenv" in l) == 2, log
