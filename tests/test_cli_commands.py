from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = str(Path(__file__).resolve().parent.parent / "src")


def run(args, tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("NO_COLOR", "GOBLIN_DEBUG")}
    env["PYTHONPATH"] = SRC
    cwd = tmp_path / "cwd"
    cwd.mkdir(exist_ok=True)
    return subprocess.run([sys.executable, "-c", "import sys;from prompt_goblin.cli import main;sys.exit(main(sys.argv[1:]))"] + args,
                          capture_output=True, text=True, env=env, cwd=str(cwd), stdin=subprocess.DEVNULL)


def state(tmp_path):
    return json.loads((tmp_path / "state" / "prompt-goblin" / "state.json").read_text())


def plain(r):
    return r.stdout.split("\n")[1]


@pytest.mark.parametrize("argv", [
    ["record"],
    ["record", "--exit=1", "--w1=make", "--w2=", "--duration=5"],
    ["record", "--exit", "2", "--w1", "git", "--w2", "commit", "--duration", "9"],
    ["record", "--exit=127", "--w1=", "--w2=", "--duration=1"],
    ["record", "--bogus", "x", "--exit"],
    ["record", "garbage", "--help", "-h", "--w1=a b"],
    ["record", "--exi=3", "--=", "--"],
])
def test_record_silent(argv, tmp_path):
    r = run(argv, tmp_path)
    assert r.returncode == 0 and r.stdout == "" and r.stderr == ""
    assert not (tmp_path / "state" / "prompt-goblin" / "state.json").exists()


@pytest.mark.parametrize("cmd", ["pet", "feed"])
def test_pet_feed_love(cmd, tmp_path):
    r = run([cmd], tmp_path)
    assert r.returncode == 0 and r.stderr == ""
    assert len(r.stdout.strip().splitlines()) == 1 and "\x1b" not in r.stdout
    st = state(tmp_path)
    assert st["mood"] == "love" and st["mood_age"] == 0 and st["counters"]["pets"] == 1
    p = run(["prompt", "--shell=zsh", "--exit=0", "--w1=goblin", "--w2="], tmp_path)
    assert plain(p) == "(^ 3 ^)~"
    st2 = state(tmp_path)
    assert st2["mood"] == "love" and st2["mood_age"] == 0 and st2["counters"]["commands"] == 0


def test_sleep_then_no_cmd_then_snort_then_mood(tmp_path):
    r = run(["sleep"], tmp_path)
    assert r.returncode == 0 and r.stdout == "" and r.stderr == ""
    assert state(tmp_path)["mood"] == "sleepy"
    assert plain(run(["prompt", "--shell=zsh", "--exit=0", "--w1=goblin"], tmp_path)) == "(- . -) z"
    assert plain(run(["prompt", "--shell=zsh", "--no-cmd"], tmp_path)) == "(- . -) z"
    assert plain(run(["prompt", "--shell=zsh", "--exit=0", "--w1=ls", "--w2="], tmp_path)) == "(o . O)*snort*"
    assert plain(run(["prompt", "--shell=zsh", "--exit=1", "--w1=false", "--w2="], tmp_path)) == "[1] (; _ ;)"


def test_pet_overrides_sad_and_next_command_decays(tmp_path):
    run(["prompt", "--shell=zsh", "--exit=1", "--w1=false", "--w2="], tmp_path)
    run(["pet"], tmp_path)
    assert state(tmp_path)["mood"] == "love"
    assert plain(run(["prompt", "--shell=zsh", "--exit=0", "--w1=ls", "--w2="], tmp_path)) == "(^ 3 ^)~"


def test_main_never_raises_on_odd_argv(tmp_path):
    for argv in (["pet", "extra"], [], ["nope"]):
        r = run(argv, tmp_path)
        assert r.returncode == 0
