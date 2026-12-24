"""Round-2 gap tests: SOW privacy/permission rules and design section 2 constraints."""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from shellpty import Session

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "prompt_goblin"
needs_zsh = pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not installed")


@pytest.mark.parametrize("path", sorted(SRC.glob("*.py")), ids=lambda p: p.name)
def test_py39_syntax_and_future_import(path):
    text = path.read_text()
    ast.parse(text, feature_version=(3, 9))
    if path.name != "__init__.py" and text.strip():
        assert "from __future__ import annotations" in text


def test_ci_workflow_details():
    t = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    for k in ("ubuntu-24.04", "macos-latest", '"3.9"', '"3.12"', "apt-get install -y zsh",
              ".[dev]", "python3 -m pytest -q"):
        assert k in t, k
    assert "GOBLIN_TIMING=" not in t and "GOBLIN_TIMING:" not in t


def test_ci_macos_only_on_demand():
    """Nothing starts by itself (no paid minutes: automatic runs only left red checks); macOS only when asked for."""
    t = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    on = t[t.index("\non:\n") + 5:t.index("\npermissions:")]
    assert [l.strip() for l in on.splitlines() if l.startswith("  ") and l[2] != " "] == ["workflow_dispatch:"], on
    mac = t[t.index("\n  macos:"):]
    ifs = [l.strip() for l in mac.split("steps:")[0].splitlines() if l.strip().startswith("if:")]
    assert ifs == ["if: github.event_name == 'workflow_dispatch' && inputs.macos"], ifs
    linux = t[t.index("\n  linux:"):t.index("\n  macos:")]
    assert "runs-on: ubuntu-24.04" in linux and "macos" not in linux
    assert "cancel-in-progress: true" in t


@needs_zsh
def test_stub_argv_never_has_full_command_line(tmp_path):
    with Session(tmp_path) as s:
        s.run("echo s3cr3tA -n")
        s.run("git commit -m s3cr3tB --allow-empty")
        s.run("FOO=s3cr3tC sudo -n true s3cr3tD")
        s.run("nosuchcmd_s3cr3tE")
        calls = s.stub_calls()
    log = "\n".join(calls)
    assert "s3cr3t" not in log
    flag = r"--(shell=zsh|no-cmd|exit=\d+|w1=\S*|w2=\S*|idle-s=\d+|duration=\d+|duration-ms=\d+|rmrf|tty=/dev/[\w/]+)"
    allowed = re.compile(r"^(prompt|record)( %s)*$" % flag)
    for c in calls:
        assert allowed.match(c), c


@needs_zsh
def test_w2_only_for_git_commit_push(tmp_path):
    with Session(tmp_path) as s:
        s.run("git status")
        s.run("git commit --dry-run")
        calls = [c for c in s.stub_calls() if c.startswith("record ")]
    assert any("--w1=git" in c and "--w2=commit" in c for c in calls)
    assert not any("--w2=status" in c for c in calls)


def test_state_dirs_0700_files_0600_via_real_save(tmp_path):
    from prompt_goblin import state
    state.save_state(dict(state.DEFAULT_STATE))
    state.write_config_cache(dict(state.DEFAULT_CONFIG))
    found = 0
    for base in ("XDG_STATE_HOME", "XDG_CONFIG_HOME"):
        root = Path(os.environ[base])
        for p in root.rglob("*"):
            mode = stat.S_IMODE(p.stat().st_mode)
            assert mode == (0o700 if p.is_dir() else 0o600), (p, oct(mode))
            found += 1
    assert found >= 3


def test_three_processes_large_lines_intact(tmp_path):
    from prompt_goblin import events
    p = tmp_path / "ev3.jsonl"
    code = (
        "import sys; sys.path.insert(0, %r)\n"
        "from prompt_goblin import events\n"
        "for i in range(150):\n"
        "    events.append_event('commit', {'message': '\\u00e9' * 1500, 'tag': sys.argv[1]})\n"
    ) % str(ROOT / "src")
    names = [n for n in dir(events) if "append" in n.lower() or n == "make_line"]
    if "make_line" not in names or "append_event" not in names:
        pytest.skip("events API: %s" % names)
    env = dict(os.environ, USELESS_FRIENDS_EVENTS=str(p))
    procs = [subprocess.Popen([sys.executable, "-c", code, str(k)], env=env) for k in range(3)]
    assert all(pr.wait() == 0 for pr in procs)
    lines = p.read_bytes().split(b"\n")
    assert lines[-1] == b""
    for ln in lines[:-1]:
        assert len(ln) + 1 <= 4096
        json.loads(ln)
    assert len(lines) - 1 == 450


def test_conftest_isolates_home():
    real = os.path.expanduser("~")
    for k in ("XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "USELESS_FRIENDS_EVENTS"):
        assert not os.environ[k].startswith(os.path.join(real, ".local"))
        assert not os.environ[k].startswith(os.path.join(real, ".config"))
