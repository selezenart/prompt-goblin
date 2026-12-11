from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SRC = str(Path(__file__).resolve().parent.parent / "src")


def run(args, tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("NO_COLOR", "GOBLIN_DEBUG")}
    env["PYTHONPATH"] = SRC
    cwd = tmp_path / "cwd"
    cwd.mkdir(exist_ok=True)
    return subprocess.run([sys.executable, "-c", "import sys;from prompt_goblin.cli import main;sys.exit(main(sys.argv[1:]))"] + args,
                          capture_output=True, text=True, env=env, cwd=str(cwd), stdin=subprocess.DEVNULL)


def _events(tmp_path):
    from prompt_goblin import events
    p = events.events_path()
    return Path(p).read_text().splitlines() if os.path.exists(p) else []


SAD = ["prompt", "--shell=zsh", "--exit=1", "--w1=false", "--w2=", "--idle-s=0"]


def _block_state_dir(tmp_path):
    # a plain file where the state dir should be: every write fails, even as root
    (tmp_path / "state").write_text("not a dir")


def test_prompt_unwritable_state_logs_no_mood_event(tmp_path):
    _block_state_dir(tmp_path)
    r = run(SAD, tmp_path)
    assert r.returncode == 0 and r.stderr == ""
    assert not [l for l in _events(tmp_path) if '"mood"' in l]


def test_prompt_writable_logs_mood_event_once(tmp_path):
    r = run(SAD, tmp_path)
    assert r.returncode == 0 and r.stderr == ""
    assert len([l for l in _events(tmp_path) if '"mood"' in l]) == 1


def test_pet_unwritable_state_logs_no_mood_event(tmp_path):
    _block_state_dir(tmp_path)
    r = run(["sleep"], tmp_path)
    assert r.returncode == 0 and r.stderr == ""
    assert not [l for l in _events(tmp_path) if '"mood"' in l]


def test_pet_writable_logs_mood_event_once(tmp_path):
    r = run(["sleep"], tmp_path)
    assert r.returncode == 0
    assert len([l for l in _events(tmp_path) if '"mood"' in l]) == 1
