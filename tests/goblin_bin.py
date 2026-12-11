"""Find the real `goblin` console script for the end-to-end tests.

Looked up next to sys.executable (venv / pipx / pip install -e .), then in the sysconfig scripts dir
of the user scheme (`pip install --user`). Missing = assertion failure, never a skip: CI must not
silently skip the end-to-end tests.
"""
from __future__ import annotations

import os
import sys
import sysconfig
from pathlib import Path


def _user_scripts_dir():
    schemes = sysconfig.get_scheme_names()
    for name in ("%s_user" % os.name, "osx_framework_user"):
        if name in schemes:
            yield Path(sysconfig.get_path("scripts", name))


def find_goblin() -> Path:
    cands = [Path(sys.executable).parent / "goblin"] + [d / "goblin" for d in _user_scripts_dir()]
    for c in cands:
        if c.exists():
            return c
    raise AssertionError("goblin console script missing (looked in %s): run `pip install -e .`"
                         % ", ".join(str(c.parent) for c in cands))


GOBLIN = find_goblin()


def bash_bins():
    """bash binaries to run the bash cases with: None = whatever Session picks (GOBLIN_TEST_BASH, else
    PATH bash). With GOBLIN_TEST_BASH set that is the only one; otherwise /bin/bash is added when it is
    a different file than PATH bash (macOS 3.2), so no two params run the same bash."""
    bins = [None]
    if not os.environ.get("GOBLIN_TEST_BASH"):
        import shutil
        path_bash = shutil.which("bash")
        if Path("/bin/bash").exists() and os.path.realpath("/bin/bash") != os.path.realpath(path_bash or ""):
            bins.append("/bin/bash")
    return bins
