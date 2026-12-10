from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SRC = str(Path(__file__).resolve().parent.parent / "src")
FORBIDDEN = ("argparse", "subprocess", "tomllib", "typing", "dataclasses", "inspect", "tempfile",
             "shutil", "datetime", "fcntl", "prompt_goblin.config", "prompt_goblin.gitinfo",
             "prompt_goblin.events")

CODE = """
import json, sys
sys.path.insert(0, %r)
from prompt_goblin import cli
cli.main(sys.argv[1:])
sys.stderr.write(json.dumps(sorted(sys.modules)))
"""


def test_prompt_hot_path_imports(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "GOBLIN_DEBUG"}
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    r = subprocess.run([sys.executable, "-I", "-c", CODE % SRC, "prompt", "--shell=zsh", "--exit=1",
                        "--w1=false", "--w2=", "--idle-s=0"],
                       capture_output=True, text=True, env=env, cwd=str(cwd), stdin=subprocess.DEVNULL)
    assert r.stdout.split("\n")[1] == "[1] (; _ ;)"
    mods = json.loads(r.stderr)
    bad = [m for m in mods if m in FORBIDDEN or m.split(".")[0] in ("argparse", "subprocess", "tomllib", "typing")]
    assert not bad, bad
    assert "prompt_goblin.mood" in mods and "prompt_goblin.state" in mods
