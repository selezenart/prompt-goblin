from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SRC = str(Path(__file__).resolve().parent.parent / "src")
FORBIDDEN = ("argparse", "subprocess", "tomllib", "typing", "dataclasses", "inspect", "tempfile",
             "shutil", "datetime", "fcntl", "prompt_goblin.config", "prompt_goblin.gitinfo",
             "prompt_goblin.events", "prompt_goblin.sprites", "prompt_goblin.animate")

CODE = """
import json, sys
sys.path.insert(0, %r)
from prompt_goblin import cli
cli.main(sys.argv[1:])
sys.stderr.write(json.dumps(sorted(sys.modules)))
"""


ALWAYS = ("argparse", "subprocess", "tomllib", "typing")
# design 2.1: on a persisted mood change only, .events (lazy) and datetime (through it) may appear.
MOOD_CHANGE_ALLOWED = ("prompt_goblin.events", "datetime", "_datetime")


def _mods(tmp_path, *flags):
    env = {k: v for k, v in os.environ.items() if k != "GOBLIN_DEBUG"}
    cwd = tmp_path / "cwd"
    cwd.mkdir(exist_ok=True)
    r = subprocess.run([sys.executable, "-I", "-c", CODE % SRC, "prompt", "--shell=zsh", *flags],
                       capture_output=True, text=True, env=env, cwd=str(cwd), stdin=subprocess.DEVNULL)
    return r.stdout, json.loads(r.stderr)


def _bad(mods, forbidden):
    return [m for m in mods if m in forbidden or m.split(".")[0] in ALWAYS]


def test_prompt_hot_path_no_change(tmp_path):
    out, mods = _mods(tmp_path, "--exit=0", "--w1=ls", "--w2=", "--idle-s=0")
    assert out.split("\n")[1] == "(o . o)"
    assert not _bad(mods, FORBIDDEN), _bad(mods, FORBIDDEN)
    assert "prompt_goblin.mood" in mods and "prompt_goblin.state" in mods


def test_prompt_hot_path_mood_change(tmp_path):
    out, mods = _mods(tmp_path, "--exit=1", "--w1=false", "--w2=", "--idle-s=0")
    assert out.split("\n")[1] == "[1] (; _ ;)"
    forbidden = tuple(m for m in FORBIDDEN if m not in MOOD_CHANGE_ALLOWED)
    assert not _bad(mods, forbidden), _bad(mods, forbidden)


def test_prompt_hot_path_with_glance_allowed_modules(tmp_path):
    """A garden event read + a window cache + a glance face: .glance is fine, winpos/subprocess never."""
    import time
    env_log = os.environ["USELESS_FRIENDS_EVENTS"]
    cwd = tmp_path / "cwd"
    cwd.mkdir(exist_ok=True)
    args = ["--shell=zsh", "--exit=0", "--w1=ls", "--w2=", "--idle-s=0", "--tty=/dev/ttys042"]
    env = {k: v for k, v in os.environ.items() if k != "GOBLIN_DEBUG"}
    run = lambda: subprocess.run([sys.executable, "-I", "-c", CODE % SRC, "prompt", *args],
                                 capture_output=True, text=True, env=env, cwd=str(cwd), stdin=subprocess.DEVNULL)
    open(env_log, "a").close()
    run()                                   # sets the cursor
    with open(env_log, "a") as f:
        f.write(json.dumps({"v": 1, "ts": "2026-12-11T10:02:00+01:00", "source": "commit-garden",
                            "event": "garden", "data": {"change": "grow", "x": 5, "y": 5}}) + "\n")
    r = run()
    mods = json.loads(r.stderr)
    assert "( ^ v ^)" in r.stdout.split("\n")[1] or "^ v ^" in r.stdout.split("\n")[1], r.stdout
    assert "prompt_goblin.glance" in mods
    forbidden = FORBIDDEN + ("prompt_goblin.winpos",)
    assert not _bad(mods, forbidden), _bad(mods, forbidden)
    # unchanged log: still no winpos/subprocess, and a stat only
    r = run()
    assert not _bad(json.loads(r.stderr), forbidden)
