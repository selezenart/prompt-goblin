"""__goblin_split table (design 6.3), run in a non-login interactive zsh with the stub."""
from __future__ import annotations

import shutil
import subprocess

import pytest

from shellpty import HOOKS, base_env

pytestmark = pytest.mark.skipif(shutil.which("zsh") is None, reason="zsh not installed")

CASES = [
    # line, w1, w2, rmrf
    ("rm -rf x", "rm", "", "1"),
    ("rm -fr x", "rm", "", "1"),
    ("rm -Rf x", "rm", "", "1"),
    ("rm -r -f x", "rm", "", "1"),
    ("rm -f -r x", "rm", "", "1"),
    ("rm --recursive --force x", "rm", "", "1"),
    ("rm -rfv x", "rm", "", "1"),
    ("rm -r --force x", "rm", "", "1"),
    ("sudo rm -rf x", "rm", "", "1"),
    ("/bin/rm -rf x", "rm", "", "1"),
    ("rm -r x", "rm", "", ""),
    ("rm -f x", "rm", "", ""),
    ("rm -- -rf", "rm", "", ""),
    ("echo rm -rf", "echo", "", ""),
    ("rm x; ls -rf", "rm", "", ""),
    ("rm x && ls -rf", "rm", "", ""),
    ("sudo ls", "ls", "", ""),
    ("env FOO=1 BAR=2 make all", "make", "", ""),
    ("FOO=1 make", "make", "", ""),
    ("command ls", "ls", "", ""),
    ("/usr/bin/git commit -m x", "git", "commit", ""),
    ("git push origin main", "git", "push", ""),
    ("git status", "git", "", ""),
    ("git log commit", "git", "", ""),
    ("export TOKEN=abc", "export", "", ""),
    ("ls commit", "ls", "", ""),
    ("sudo git commit", "git", "commit", ""),
    ("'rm' -rf x", "rm", "", "1"),
]


def run_split(tmp_path, line):
    env = base_env(tmp_path)
    script = (
        'source "%s"; __goblin_split "$1"; print -r -- "$__goblin_w1|$__goblin_w2|$__goblin_rmrf"' % (HOOKS / "zsh.sh")
    )
    r = subprocess.run(["zsh", "-f", "-i", "-c", script, "zsh", line], env=env,
                       capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    out = [l for l in r.stdout.splitlines() if "|" in l]
    assert out, (r.stdout, r.stderr)
    return out[-1].split("|")


@pytest.mark.parametrize("line,w1,w2,rmrf", CASES)
def test_split(tmp_path, line, w1, w2, rmrf):
    assert run_split(tmp_path, line) == [w1, w2, rmrf]


def test_w1_capped_at_64(tmp_path):
    w1, _, _ = run_split(tmp_path, "a" * 100 + " x")
    assert w1 == "a" * 64
