from __future__ import annotations

import os
import re
import shutil
import subprocess

import pytest

from prompt_goblin import gitinfo

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def _git(repo, *args):
    env = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
           "PATH": __import__("os").environ["PATH"], "HOME": str(repo)}
    return subprocess.run(["git", *args], cwd=str(repo), env=env, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    r = tmp_path / "libft"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.name", "Test")
    _git(r, "config", "user.email", "t@example.com")
    _git(r, "config", "commit.gpgsign", "false")
    (r / "a.txt").write_text("a")
    _git(r, "add", "a.txt")
    _git(r, "commit", "-q", "-m", "fix: leak in ft_split")
    return r


def test_normal_commit(repo):
    info = gitinfo.head_commit(str(repo))
    assert info["repo"] == "libft"
    assert info["branch"] == "main"
    assert re.fullmatch(r"[0-9a-f]{7,}", info["hash"])
    assert info["message"] == "fix: leak in ft_split"


def test_detached_head(repo):
    _git(repo, "checkout", "-q", "--detach")
    assert gitinfo.head_commit(str(repo))["branch"] == "HEAD"


def test_amend_gives_new_hash(repo):
    old = gitinfo.head_commit(str(repo))["hash"]
    _git(repo, "commit", "-q", "--amend", "-m", "new subject")
    info = gitinfo.head_commit(str(repo))
    assert info["hash"] != old
    assert info["message"] == "new subject"


def test_non_repo_is_none(tmp_path):
    d = tmp_path / "plain"
    d.mkdir()
    assert gitinfo.head_commit(str(d)) is None


def test_git_missing_is_none(repo, monkeypatch):
    monkeypatch.setenv("PATH", str(repo / "nowhere"))
    assert gitinfo.head_commit(str(repo)) is None


def test_is_commit():
    al = ["gc", "gcm"]
    assert gitinfo.is_commit("git", "commit", 0, al)
    assert gitinfo.is_commit("gc", "", 0, al)
    assert not gitinfo.is_commit("git", "commit", 1, al)
    assert not gitinfo.is_commit("gc", "", 1, al)
    assert not gitinfo.is_commit("git", "status", 0, al)
    assert not gitinfo.is_commit("", "", 0, al)
