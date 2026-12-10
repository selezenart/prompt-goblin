from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _repo_head():
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=False).stdout.strip()
    except OSError:
        return ""


@pytest.fixture(scope="session", autouse=True)
def _repo_untouched():
    """Fail the run if any test commits into (or moves HEAD of) the real repo."""
    before = _repo_head()
    yield
    after = _repo_head()
    assert after == before, "a test changed HEAD of the prompt-goblin repo: %s -> %s" % (before, after)


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    """Point every XDG path and the event log at tmp_path, never the real home."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("USELESS_FRIENDS_EVENTS", str(tmp_path / "events.jsonl"))
