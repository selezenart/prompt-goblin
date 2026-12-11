"""Round 3: pty tests of the zsh hook with the REAL goblin CLI (no stub), isolated HOME/ZDOTDIR/XDG."""
from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from goblin_bin import GOBLIN
from shellpty import Session

ROOT = Path(__file__).resolve().parent.parent
REAL = GOBLIN

pytestmark = [
    pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not installed"),
]

PROBE = (
    '__r3probe() { print -r -- "$?|$GOBLIN_SEGMENT_PLAIN" >> "%s"; }\n'
    "autoload -Uz add-zsh-hook; add-zsh-hook precmd __r3probe\n"
)


def _install(tmp: Path, wrap: bool = False) -> Path:
    """Put the real CLI on PATH as tmp/bin/goblin (symlink, or an argv-logging wrapper)."""
    b = tmp / "bin"
    b.mkdir(parents=True, exist_ok=True)
    dst = b / "goblin"
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    if wrap:
        dst.write_text('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s/argv.log"\nexec "%s" "$@"\n' % (tmp, REAL))
        dst.chmod(dst.stat().st_mode | stat.S_IXUSR)
    else:
        dst.symlink_to(REAL)
    return dst


def mk(tmp_path, wrap=False, rc_extra="", **kw):
    _install(tmp_path, wrap)
    path = "%s:/usr/bin:/bin:/usr/sbin:/sbin" % (tmp_path / "bin")
    probe_file = tmp_path / "r3probe.log"
    rc = 'eval "$(goblin init zsh)"\n' + PROBE % probe_file + rc_extra
    s = Session(tmp_path, hook=False, with_stub=False, rc_extra=rc,
                env_extra={"PATH": path}, **kw)
    s.r3 = probe_file
    return s


def probes(s):
    import time
    time.sleep(0.2)
    return s.r3.read_text().splitlines() if s.r3.exists() else []


def test_ac1_init_shows_goblin(tmp_path):
    with mk(tmp_path) as s:
        p = probes(s)
        assert p, "no first prompt probe"
        assert re.search(r"\(o \. o\)", p[0]), p
        assert s.run("print -r -- HOOK=$GOBLIN_HOOK").count("HOOK=1") >= 1


def test_ac1_init_output_is_baked_and_clean(tmp_path):
    out = subprocess.run([str(REAL), "init", "zsh"], capture_output=True, text=True,
                         env={**os.environ, "XDG_STATE_HOME": str(tmp_path / "s"),
                              "XDG_CONFIG_HOME": str(tmp_path / "c")}).stdout
    assert out.startswith("__GOBLIN_IDLE_S=600\n")
    assert re.search(r"add-zsh-hook precmd\s+__goblin_precmd", out)


def test_ac2_false_sad_on_very_next_prompt(tmp_path):
    with mk(tmp_path) as s:
        s.run("false")
        p = probes(s)
        assert p[-1] == "1|[1] (; _ ;)", p


def test_ac2_decay_back_to_ok(tmp_path):
    """mood_decay_prompts defaults to 3: the face stays sad for two `true`s and is ok on the third."""
    with mk(tmp_path) as s:
        s.run("false")
        seen = []
        for _ in range(3):
            s.run("true")
            seen.append(probes(s)[-1])
        assert seen == ["0|(; _ ;)", "0|(; _ ;)", "0|(o . o)"], seen


def test_ac2_empty_enter_changes_nothing(tmp_path):
    with mk(tmp_path) as s:
        s.run("false")
        s.run("true")  # one ok command, mood moves toward decay
        seg_probe = probes(s)[-1]
        files = list((tmp_path / "state").rglob("state.json"))
        assert files
        snap = files[0].read_text()
        for _ in range(4):
            s.enter()
        assert files[0].read_text() == snap
        out = s.run("print -r -- SEG=$GOBLIN_SEGMENT_PLAIN")
        assert "SEG=" + seg_probe.split("|", 1)[1] in out


def test_ac2_empty_enter_makes_no_real_goblin_call(tmp_path):
    with mk(tmp_path, wrap=True) as s:
        s.run("true")
        import time; time.sleep(0.3)
        n = len((tmp_path / "argv.log").read_text().splitlines())
        s.enter(); s.enter()
        time.sleep(0.3)
        assert len((tmp_path / "argv.log").read_text().splitlines()) == n


def test_ac8_no_command_arguments_in_argv(tmp_path):
    with mk(tmp_path, wrap=True) as s:
        s.run("echo s3cr3t-arg hunter2xyz && false")
        s.run("hunter2xyz s3cr3t-token")
        s.run("git commit -m s3cr3tmsg")
        s.run("rm -rf /nonexistent-s3cr3t-dir")
        log = (tmp_path / "argv.log")
        import time; time.sleep(0.4)
        text = log.read_text()
        assert text.strip()
        for needle in ("s3cr3t", "hunter2xyz", "nonexistent"):
            assert needle not in text, text
        assert "--w1=echo" in text


def test_ac7_state_and_cache_deleted_no_error(tmp_path):
    with mk(tmp_path) as s:
        s.run("false")
        sd = tmp_path / "state"
        assert list(sd.rglob("state.json"))
        shutil.rmtree(sd)
        out = s.run("true")
        assert "Traceback" not in out and "rror" not in out
        assert list(sd.rglob("state.json")), "state not recreated"
        out = s.run("false")
        assert "Traceback" not in out
        assert probes(s)[-1] == "1|[1] (; _ ;)"


def test_ac7_config_cache_deleted_init_ok_and_recreated(tmp_path):
    env = {**os.environ, "XDG_STATE_HOME": str(tmp_path / "s"), "XDG_CONFIG_HOME": str(tmp_path / "c")}
    r = subprocess.run([str(REAL), "init", "zsh"], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and r.stderr == "" and r.stdout
    r = subprocess.run([str(REAL), "prompt", "--shell=zsh", "--no-cmd"], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and r.stderr == ""
    caches = list((tmp_path / "s").rglob("config.cache.json"))
    assert caches, "config.cache.json not recreated by init"
