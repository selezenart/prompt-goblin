from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = str(Path(__file__).resolve().parent.parent / "src")


def run(args, tmp_path, env_extra=None):
    env = {k: v for k, v in os.environ.items() if k not in ("NO_COLOR", "GOBLIN_DEBUG")}
    env["PYTHONPATH"] = SRC
    env.update(env_extra or {})
    cwd = tmp_path / "cwd"
    cwd.mkdir(exist_ok=True)
    return subprocess.run([sys.executable, "-c", "import sys;from prompt_goblin.cli import main;sys.exit(main(sys.argv[1:]))"] + args,
                          capture_output=True, text=True, env=env, cwd=str(cwd), stdin=subprocess.DEVNULL)


def state_file(tmp_path):
    return tmp_path / "state" / "prompt-goblin" / "state.json"


def test_sad_two_lines(tmp_path):
    r = run(["prompt", "--shell=zsh", "--exit=1", "--w1=false", "--w2=", "--idle-s=0"], tmp_path)
    assert r.returncode == 0 and r.stderr == ""
    seg, plain = r.stdout.split("\n")
    assert "[1]" in seg and "(; _ ;)" in seg and "\x1b" in seg
    assert plain == "[1] (; _ ;)"


def test_ok_no_badge(tmp_path):
    r = run(["prompt", "--shell=zsh", "--exit=0", "--w1=ls", "--w2=", "--idle-s=0"], tmp_path)
    seg, plain = r.stdout.split("\n")
    assert plain == "(o . o)" and "[" not in plain


def test_no_cmd_leaves_state(tmp_path):
    r = run(["prompt", "--shell=zsh", "--no-cmd"], tmp_path)
    assert r.stdout.split("\n")[1] == "(o . o)"
    assert not state_file(tmp_path).exists()


def test_bash_escaping_wrappers(tmp_path):
    r = run(["prompt", "--shell=bash", "--exit=2", "--w1=x"], tmp_path)
    seg, plain = r.stdout.split("\n")
    assert "\\[" in seg and "%{" not in seg and plain == "[2] (; _ ;)"


def test_no_color_env(tmp_path):
    r = run(["prompt", "--shell=zsh", "--exit=0", "--w1=ls"], tmp_path, {"NO_COLOR": "1"})
    seg, plain = r.stdout.split("\n")
    assert seg == plain == "(o . o)"


def test_state_updated(tmp_path):
    run(["prompt", "--shell=zsh", "--exit=1", "--w1=false"], tmp_path)
    st = json.loads(state_file(tmp_path).read_text())
    assert st["mood"] == "sad" and st["counters"]["commands"] == 1 and st["counters"]["fails"] == 1
    assert st["last_segment"] == "[1] (; _ ;)"
    run(["prompt", "--shell=zsh", "--exit=0", "--w1=git", "--w2=commit"], tmp_path)
    st = json.loads(state_file(tmp_path).read_text())
    assert st["mood"] == "love" and st["counters"]["commits"] == 1


def test_state_carries_over(tmp_path):
    run(["prompt", "--shell=zsh", "--exit=1", "--w1=false"], tmp_path)
    r = run(["prompt", "--shell=zsh", "--no-cmd"], tmp_path)
    assert r.stdout.split("\n")[1] == "(; _ ;)"


def test_corrupt_state_still_prints(tmp_path):
    f = state_file(tmp_path)
    f.parent.mkdir(parents=True)
    f.write_text("{not json")
    r = run(["prompt", "--shell=zsh", "--exit=0", "--w1=ls"], tmp_path)
    assert r.returncode == 0 and r.stdout.split("\n")[1] == "(o . o)"


def test_w1_starting_with_dash(tmp_path):
    r = run(["prompt", "--shell=zsh", "--exit=0", "--w1=-rf", "--w2=--x"], tmp_path)
    assert r.returncode == 0 and r.stdout.split("\n")[1] == "(o . o)"
    r = run(["prompt", "--shell", "zsh", "--exit", "0", "--w1", "-x", "--w2", ""], tmp_path)
    assert r.returncode == 0 and r.stdout.split("\n")[1] == "(o . o)"


@pytest.mark.parametrize("args", [
    ["prompt", "--exit=abc"], ["prompt", "--idle-s=zz"], ["prompt", "--exit"],
    ["prompt", "--exit=1e9999999999"],
])
def test_garbage_args_silent(args, tmp_path):
    r = run(args, tmp_path)
    assert r.returncode == 0 and r.stdout == "" and r.stderr == ""


@pytest.mark.parametrize("tok", ["\xff", "--=", "-", "--", "---exit=1"])
def test_hostile_token_alone_is_harmless(tok, tmp_path):
    r = run(["prompt", "--shell=zsh", "--exit=1", tok], tmp_path)
    assert r.returncode == 0 and r.stderr == "" and r.stdout.split("\n")[1] == "[1] (; _ ;)"


def test_non_utf8_argv_bytes(tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("NO_COLOR", "GOBLIN_DEBUG")}
    env["PYTHONPATH"] = SRC
    (tmp_path / "cwd").mkdir(exist_ok=True)
    code = b"import sys;from prompt_goblin.cli import main;sys.exit(main(sys.argv[1:]))"
    argv = [sys.executable.encode(), b"-c", code, b"prompt", b"--shell=zsh", b"--exit=1",
            b"--w1=\xff\xfe", b"--w2=\x80", b"\xc3\x28"]
    r = subprocess.run(argv, capture_output=True, env=env, cwd=str(tmp_path / "cwd"), stdin=subprocess.DEVNULL)
    assert r.returncode == 0 and r.stderr == b"" and r.stdout.split(b"\n")[1] == b"[1] (; _ ;)"


@pytest.mark.parametrize("minutes", [1e307, 1e200, 1441, float("inf")])
def test_init_clamps_huge_idle(minutes, tmp_path):
    cfg = tmp_path / "state" / "prompt-goblin" / "config.cache.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text('{"v": 1, "idle_minutes": %s}' % ("Infinity" if minutes == float("inf") else repr(minutes)))
    r = run(["init", "zsh"], tmp_path)
    assert r.stdout.startswith("__GOBLIN_IDLE_S=600\n") and r.stderr == ""


def test_idle_seconds_unit():
    from prompt_goblin.cli import _idle_seconds
    assert _idle_seconds({"idle_minutes": 1440}) == 86400
    assert _idle_seconds({"idle_minutes": 1e307}) == 600
    assert _idle_seconds({"idle_minutes": float("nan")}) == 600
    assert _idle_seconds({"idle_minutes": "x"}) == 600


def test_closed_stdout_no_stderr(tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("NO_COLOR", "GOBLIN_DEBUG")}
    env["PYTHONPATH"] = SRC
    (tmp_path / "cwd").mkdir(exist_ok=True)
    cmd = [sys.executable, "-c", "import sys;from prompt_goblin.cli import main;sys.exit(main(sys.argv[1:]))",
           "prompt", "--shell=zsh", "--exit=1"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                         cwd=str(tmp_path / "cwd"), stdin=subprocess.DEVNULL)
    p.stdout.close()
    err = p.stderr.read()
    assert p.wait() == 0 and err == b""


def test_unknown_flags_ignored(tmp_path):
    r = run(["prompt", "--bogus=1", "--shell=zsh", "--exit=1"], tmp_path)
    assert r.stdout.split("\n")[1] == "[1] (; _ ;)"


def test_debug_prints_traceback(tmp_path):
    r = run(["prompt", "--exit=abc"], tmp_path, {"GOBLIN_DEBUG": "1"})
    assert r.returncode == 0 and r.stdout == "" and "Traceback" in r.stderr


def test_init_zsh(tmp_path):
    # config.toml is the source of truth; init rebuilds the cache from it (T19).
    cfg = tmp_path / "config" / "prompt-goblin" / "config.toml"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("idle_minutes = 0.5\n")
    r = run(["init", "zsh"], tmp_path)
    assert r.stdout.startswith("__GOBLIN_IDLE_S=30\n__GOBLIN_PLACEMENT=${GOBLIN_PLACEMENT:-default}\n")
    assert "__goblin_precmd" in r.stdout and r.stderr == ""


def test_init_default_idle_and_bad_shell(tmp_path):
    assert run(["init", "bash"], tmp_path).stdout.startswith("__GOBLIN_IDLE_S=600\n")
    r = run(["init", "fish"], tmp_path)
    assert r.returncode == 0 and r.stdout == ""


def test_other_subcommands_exit_zero(tmp_path):
    for a in (["pet"], ["status"], ["record", "--exit=1"], [], ["nonsense"]):
        assert run(a, tmp_path).returncode == 0
