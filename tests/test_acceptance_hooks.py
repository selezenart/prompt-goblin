"""Milestone 2 acceptance tests (SOW 12: AC1, AC2, AC5; design 15: Q3), zsh and bash, REAL goblin CLI.

One readable file named after the criteria. Short on purpose: test_r3_zsh_real.py and test_r5_e2e.py
already prove most of this in detail (argv privacy, config baking, pet/feed/sleep, the timing edges);
here each criterion is checked once per shell at acceptance level.

Rules kept here: the CLI comes from sys.executable's bin dir (missing = failure, not a skip); HOME,
ZDOTDIR, XDG_*, cwd and the event log live in tmp_path; git cannot climb out of it; nothing touches
the network or the repo. Tests that are not about live sleep switch it off the supported way (a user
TMOUT in the rc). Idle is made tiny by writing idle_minutes = 0.05 straight into the config cache
with state.write_config_cache. Every wait is a tolerant poll.

Run the bash cases against /bin/bash (3.2 on macOS) as well:  GOBLIN_TEST_BASH=/bin/bash pytest ...
"""
from __future__ import annotations

import importlib.util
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
PY = Path(sys.executable)
REAL = PY.parent / "goblin"

assert REAL.exists(), "goblin console script missing next to %s: run `pip install -e .`" % sys.executable

OK, SAD, SLEEPY, SNORT = "(o . o)", "(; _ ;)", "(- . -) z", "(o . O)*snort*"
IDLE_S = 3  # idle_minutes = 0.05

_SHELLS = [pytest.param("zsh", None, id="zsh",
                        marks=pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not installed")),
           pytest.param("bash", None, id="bash")]
# on Linux (usrmerge) /bin/bash and PATH bash are the same file: don't run everything twice
if Path("/bin/bash").exists() and os.path.realpath("/bin/bash") != os.path.realpath(shutil.which("bash") or ""):
    _SHELLS.append(pytest.param("bash", "/bin/bash", id="bash-/bin/bash"))
SHELLS = pytest.mark.parametrize("shell,bashbin", _SHELLS)


# ---------------------------------------------------------------- helpers
def iso_env(tmp: Path) -> dict:
    return {"HOME": str(tmp / "home"), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
            "XDG_STATE_HOME": str(tmp / "state"), "XDG_CONFIG_HOME": str(tmp / "config"),
            "XDG_DATA_HOME": str(tmp / "data"), "USELESS_FRIENDS_EVENTS": str(tmp / "events.jsonl"),
            "GIT_CEILING_DIRECTORIES": str(tmp), "LANG": "en_US.UTF-8"}


def bake_idle(tmp: Path, minutes: float = 0.05) -> None:
    """Write the config cache directly (no config.toml involved) so `goblin init` bakes the idle gap."""
    (tmp / "home").mkdir(parents=True, exist_ok=True)
    code = ("import sys;sys.path.insert(0,%r);from prompt_goblin import state;"
            "c=state._copy(state.DEFAULT_CONFIG);c['idle_minutes']=%r;state.write_config_cache(c)"
            % (str(ROOT / "src"), minutes))
    r = subprocess.run([str(PY), "-I", "-c", code], env=iso_env(tmp), capture_output=True, text=True, cwd=str(tmp))
    assert r.returncode == 0 and r.stderr == "", r.stderr


def install_wrapper(tmp: Path, goblin: Path) -> None:
    """tmp/bin/goblin = argv-logging wrapper around the given real CLI (never a stub)."""
    b = tmp / "bin"
    b.mkdir(parents=True, exist_ok=True)
    dst = b / "goblin"
    dst.write_text('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s/argv.log"\nexec "%s" "$@"\n' % (tmp, goblin))
    dst.chmod(dst.stat().st_mode | stat.S_IXUSR)


def argv_lines(tmp: Path):
    time.sleep(0.4)  # `record` runs in the background
    f = tmp / "argv.log"
    return f.read_text().splitlines() if f.exists() else []


def start(tmp_path, shell, bashbin, monkeypatch, goblin_cmd="goblin", tmout=True, idle_min=None, **kw):
    """Interactive shell (idle gap = the 10 minute default unless idle_min is given) with `eval "$(<goblin_cmd> init <shell>)"` in the rc and a probe that appends
    '<exit>|<plain segment>' for every prompt. goblin_cmd is `goblin` (a PATH wrapper around the dev CLI
    that logs argv) or the absolute path of an installed CLI."""
    tmp = Path(tmp_path)
    if idle_min is not None:  # only tests about the idle gap shrink it; the rest keep the 10 minute default
        bake_idle(tmp, idle_min)
    probe = tmp / "probe.log"
    path = "/usr/bin:/bin:/usr/sbin:/sbin"
    if goblin_cmd == "goblin":
        install_wrapper(tmp, REAL)
        path = "%s:%s" % (tmp / "bin", path)
    else:  # an installed CLI: its venv bin dir is on PATH, as pipx/pip would do (the hook calls `goblin`)
        path = "%s:%s" % (Path(goblin_cmd).parent, path)
    init = 'eval "$(%s init %s)"\n' % (goblin_cmd, shell)
    if shell == "zsh":
        rc = ("TMOUT=3600\n" if tmout else "") + init + (
            '__acprobe() { print -r -- "$?|$GOBLIN_SEGMENT_PLAIN" >> "%s"; }\n'
            "autoload -Uz add-zsh-hook; add-zsh-hook precmd __acprobe\n" % probe)
    else:
        # the user's PROMPT_COMMAND must exist before bash-preexec loads (upstream rule)
        rc = ('PROMPT_COMMAND="${PROMPT_COMMAND:+$PROMPT_COMMAND;}"\'echo "$?|$GOBLIN_SEGMENT_PLAIN" >> "%s"\'\n'
              % probe) + init
    if bashbin:
        monkeypatch.setenv("GOBLIN_TEST_BASH", bashbin)
    s = Session(tmp, shell=shell, hook=False, with_stub=False, rc_extra=rc, env_extra={"PATH": path}, **kw)
    s.probe = probe
    return s


def probes(s):
    # no wait needed: the probe runs in precmd, before the prompt mark that R/E already waited for
    return s.probe.read_text().splitlines() if s.probe.exists() else []


def last(s):
    return probes(s)[-1]


def seg(s):
    """The plain segment of the most recent prompt."""
    return last(s).split("|", 1)[1]


def drain(s, secs=0.3):
    try:
        s.child.expect_exact("\0never\0", timeout=secs)
    except (pexpect.TIMEOUT, pexpect.EOF):
        pass


def R(s, line):
    """Run one line, then swallow any prompt redraw so the next command starts in sync."""
    out = s.run(line)
    try:
        s.child.expect_exact("\0never\0", timeout=0.4)
    except (pexpect.TIMEOUT, pexpect.EOF):
        out += s.child.before or ""
    return out


def E(s):
    out = s.enter()
    drain(s, 0.4)
    return out


def wait_until(pred, secs=20.0, s=None):
    end = time.time() + secs
    while time.time() < end:
        if pred():
            return True
        drain(s) if s is not None else time.sleep(0.1)
    return False


def idle_gap():
    # floor(b)-floor(a) > (b-a)-1, so a real gap above IDLE_S always reads as >= IDLE_S whole seconds
    time.sleep(IDLE_S + 0.7)


def prompt_idle(tmp, exit_code):
    """--idle-s given to the LAST `goblin prompt --exit=<code>` call (the idle gap the hook measured)."""
    vals = [int(m.group(1)) for l in argv_lines(tmp) if l.startswith("prompt ") and "--exit=%d " % exit_code in l + " "
            for m in [re.search(r"--idle-s=(\d+)", l)] if m]
    assert vals, "goblin prompt was never called with --exit=%d and --idle-s" % exit_code
    return vals[-1]


# ---------------------------------------------------------------- AC1: a real install
@pytest.fixture(scope="module")
def installed_goblin(tmp_path_factory):
    """Build a wheel offline from a copy of the package sources, install it into a fresh venv, return
    <venv>/bin/goblin. Nothing is written into the repo and nothing touches the network."""
    if importlib.util.find_spec("setuptools") is None:
        pytest.fail("setuptools missing (a dev dependency): pip install -e '.[dev]'")
    base = tmp_path_factory.mktemp("ac1_install")
    src = base / "src-copy"
    src.mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copy(ROOT / name, src / name)
    shutil.copytree(ROOT / "src", src / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info", "*.pyc"))
    (base / "home").mkdir()
    env = {"HOME": str(base / "home"), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "PIP_NO_INDEX": "1",
           "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PIP_CONFIG_FILE": os.devnull, "LANG": "en_US.UTF-8"}

    def run(cmd):
        r = subprocess.run(cmd, env=env, cwd=str(base), capture_output=True, text=True)
        assert r.returncode == 0, "%s failed:\n%s\n%s" % (cmd[:4], r.stdout[-1500:], r.stderr[-1500:])

    run([str(PY), "-m", "pip", "wheel", "--no-build-isolation", "--no-deps", "--no-index",
         "-w", str(base / "dist"), str(src)])
    wheels = list((base / "dist").glob("prompt_goblin-*.whl"))
    assert len(wheels) == 1, wheels
    venv = base / "venv"
    run([str(PY), "-m", "venv", str(venv)])
    run([str(venv / "bin" / "python"), "-m", "pip", "install", "--no-index", "--no-deps", str(wheels[0])])
    exe = venv / "bin" / "goblin"
    assert exe.exists()
    return exe


def test_ac1_wheel_install_is_a_real_non_editable_install(installed_goblin):
    venv = installed_goblin.parent.parent
    r = subprocess.run([str(venv / "bin" / "python"), "-I", "-c",
                        "import prompt_goblin;print(prompt_goblin.__file__)"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    where = Path(r.stdout.strip()).resolve()
    assert "site-packages" in where.parts and venv.resolve() in where.parents, where
    assert ROOT.resolve() not in where.parents, "must not import the repo sources"


def assert_face_in_prompt(s, shell):
    """The goblin is really placed in the prompt: bash in PS1 (the drawn prompt text), zsh in RPROMPT."""
    if shell == "bash":
        out = R(s, "true")
        assert OK in out, "no face in the drawn prompt: %r" % out
    else:
        out = R(s, 'print -r -- "RP=[$RPROMPT]"')
        assert "RP=[" in out and OK in out.split("RP=[", 1)[-1], "no face in RPROMPT: %r" % out


@SHELLS
def test_ac1_installed_goblin_init_shows_a_face(tmp_path, monkeypatch, shell, bashbin, installed_goblin):
    with start(tmp_path, shell, bashbin, monkeypatch, goblin_cmd=str(installed_goblin)) as s:
        out = R(s, "echo HOOK=$GOBLIN_HOOK/$GOBLIN_HOOK_SHELL")
        assert "HOOK=1/%s" % shell in out and "Traceback" not in out
        assert_face_in_prompt(s, shell)
        assert seg(s) == OK


@SHELLS
def test_ac1_dev_cli_init_shows_a_face(tmp_path, monkeypatch, shell, bashbin):
    """Same check with the CLI next to sys.executable (the dev install)."""
    with start(tmp_path, shell, bashbin, monkeypatch) as s:
        out = R(s, "echo HOOK=$GOBLIN_HOOK/$GOBLIN_HOOK_SHELL")
        assert "HOOK=1/%s" % shell in out, out
        assert_face_in_prompt(s, shell)
        assert seg(s) == OK


# ---------------------------------------------------------------- AC2: false -> sad + [1] at once
@SHELLS
def test_ac2_false_is_sad_with_badge_on_the_very_next_prompt(tmp_path, monkeypatch, shell, bashbin):
    with start(tmp_path, shell, bashbin, monkeypatch) as s:
        R(s, "false")
        assert last(s) == "1|[1] " + SAD


@SHELLS
def test_ac2_true_decays_back_to_ok_and_empty_enter_changes_nothing(tmp_path, monkeypatch, shell, bashbin):
    with start(tmp_path, shell, bashbin, monkeypatch) as s:
        R(s, "false")
        R(s, "true")
        snapshot = seg(s)
        assert snapshot != OK, "still not ok right after the failure"
        n_calls, n_probes = len(argv_lines(tmp_path)), len(probes(s))
        for _ in range(4):
            E(s)
        assert len(argv_lines(tmp_path)) == n_calls, "empty Enter must not call goblin"
        assert {p.split("|", 1)[1] for p in probes(s)[n_probes:]} == {snapshot}
        for _ in range(2):  # decay is 3 prompts in all; the exact count is pinned by the Q3 test below
            R(s, "true")
        assert seg(s) == OK


# ---------------------------------------------------------------- Q3: sad/panic win over snort
@SHELLS
def test_q3_false_after_idle_gap_is_sad_at_once_without_snort(tmp_path, monkeypatch, shell, bashbin):
    with start(tmp_path, shell, bashbin, monkeypatch, idle_min=0.05) as s:
        R(s, "true")
        idle_gap()
        R(s, "false")
        assert last(s) == "1|[1] " + SAD
        # the wake really was pending (hook measured the gap), and sad still won over it
        assert prompt_idle(tmp_path, 1) >= IDLE_S
        R(s, "true")
        assert SNORT not in seg(s), "the wake was consumed: no later snort"


@SHELLS
def test_q3_three_trues_after_a_failure_give_ok_on_the_third(tmp_path, monkeypatch, shell, bashbin):
    with start(tmp_path, shell, bashbin, monkeypatch) as s:
        R(s, "false")
        seen = []
        for _ in range(3):
            R(s, "true")
            seen.append(seg(s))
        assert seen[-1] == OK, seen
        assert OK not in seen[:-1], seen


# ---------------------------------------------------------------- AC5 (+ Q3): idle -> sleep / snort
@SHELLS
def test_ac5_q3_true_after_idle_gap_snorts_once(tmp_path, monkeypatch, shell, bashbin):
    """After the baked gap (idle_minutes = 0.05 -> 3 s) the next ok-ish command shows snort, once. The
    user's TMOUT in the rc keeps zsh live sleep off here, so only the gap rule is tested."""
    with start(tmp_path, shell, bashbin, monkeypatch, idle_min=0.05) as s:
        R(s, "true")
        assert prompt_idle(tmp_path, 0) < IDLE_S, "no gap before the pause"
        idle_gap()
        R(s, "true")
        assert last(s) == "0|" + SNORT
        assert prompt_idle(tmp_path, 0) >= IDLE_S, "the hook must pass the measured gap to goblin prompt"
        R(s, "true")
        assert seg(s) == OK


@SHELLS
def test_ac5_time_inside_a_command_never_counts(tmp_path, monkeypatch, shell, bashbin):
    """The `vim` case: a command running longer than the idle gap gives no sleepy and no snort."""
    with start(tmp_path, shell, bashbin, monkeypatch, idle_min=0.05) as s:
        R(s, "sleep %d" % (IDLE_S + 1))
        assert seg(s) not in (SNORT, SLEEPY)
        R(s, "true")
        assert seg(s) == OK


def test_ac5_zsh_falls_asleep_without_a_keypress_then_snort_once(tmp_path, monkeypatch):
    if shutil.which("zsh") is None:
        pytest.skip("zsh not installed")
    with start(tmp_path, "zsh", None, monkeypatch, tmout=False, idle_min=0.05) as s:
        R(s, "true")
        assert wait_until(lambda: any("--no-cmd --idle-s=" in l for l in argv_lines(tmp_path)), s=s), \
            "no live-sleep call without a keypress"
        drain(s)
        s.child.sendline("print -r -- SEG=$GOBLIN_SEGMENT_PLAIN")
        s.child.expect(r"SEG=\(- \. -\) z")
        s.wait_prompt()
        drain(s, 0.4)
        assert last(s) == "0|" + SNORT
        R(s, "true")
        assert seg(s) == OK
