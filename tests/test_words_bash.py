"""__goblin_split table (design 6.3), run in a non-login interactive bash with the stub."""
from __future__ import annotations

import os
import shutil
import subprocess

import pytest

from shellpty import HOOKS, base_env

BASH = os.environ.get("GOBLIN_TEST_BASH") or shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="bash not installed")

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
    ("rm x;ls -rf", "rm", "", ""),
    ("rm x && ls -rf", "rm", "", ""),
    ("rm x&&ls -rf", "rm", "", ""),
    ("rm x | ls -rf", "rm", "", ""),
    ("rm -rf; ls", "rm", "", "1"),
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
    ('"git" "commit"', "git", "commit", ""),
    ("", "", "", ""),
    ("FOO=1", "", "", ""),
]

# Q1b: only a recognised first word survives (checked after the split).
KNOWN = [
    ("ls", True), ("echo", True), ("if", True), ("cd", True), ("gg", True), ("myfn", True),
    ("hunter2xyz", False), ("hunter2*", False), ("pa?ss", False), ("pw[1", False),
    ("=secret", False), ("-pS3cret", False), ("", False),
]


def run_in_bash(tmp_path, script, *args):
    env = base_env(tmp_path)
    pre = 'source "%s"; source "%s"; ' % (HOOKS / "bash-preexec.sh", HOOKS / "bash.sh")
    r = subprocess.run([BASH, "--noprofile", "--norc", "-i", "-c", pre + script, "bash"] + list(args),
                       env=env, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    return r


def run_split(tmp_path, line):
    r = run_in_bash(tmp_path, '__goblin_split "$1"; echo "SPLIT=$__goblin_w1|$__goblin_w2|$__goblin_rmrf"', line)
    out = [l for l in r.stdout.splitlines() if l.startswith("SPLIT=")]
    assert out, (r.stdout, r.stderr)
    return out[-1][len("SPLIT="):].split("|")


@pytest.mark.parametrize("line,w1,w2,rmrf", CASES)
def test_split(tmp_path, line, w1, w2, rmrf):
    assert run_split(tmp_path, line) == [w1, w2, rmrf]


def test_split_long_w1_capped(tmp_path):
    assert run_split(tmp_path, "a" * 200)[0] == "a" * 64


def test_split_under_hostile_options(tmp_path):
    r = run_in_bash(tmp_path, 'set -u; set -f; shopt -s nocasematch nullglob; IFS=x; '
                    '__goblin_split "$1"; echo "SPLIT=$__goblin_w1|$__goblin_w2|$__goblin_rmrf"',
                    "sudo git commit -m x")
    assert "SPLIT=git|commit|" in r.stdout, (r.stdout, r.stderr)
    assert "unbound" not in r.stderr


@pytest.mark.parametrize("word,known", KNOWN)
def test_preexec_keeps_words_only_for_known_commands(tmp_path, word, known):
    script = ("alias gg='true'; myfn() { true; }; "
              "__goblin_histnum; __goblin_preexec \"$1 x\"; echo \"W=$__goblin_w1|$__goblin_w2\"")
    r = run_in_bash(tmp_path, script, word)
    line = [l for l in r.stdout.splitlines() if l.startswith("W=")]
    assert line, (r.stdout, r.stderr)
    expect = "W=%s|" % word if known else "W=|"
    assert line[-1] == expect
