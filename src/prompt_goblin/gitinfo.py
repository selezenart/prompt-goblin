"""Commit detection for `goblin record`. Imported only by the background record path."""
from __future__ import annotations

import os
import subprocess


def is_commit(w1: str, w2: str, exit_code: int, aliases: "List[str]") -> bool:
    """True for a successful `git commit` or a configured alias (e.g. gc)."""
    if exit_code != 0:
        return False
    if w1 == "git" and w2 == "commit":
        return True
    return bool(w1) and w1 in aliases


def _git(args: "List[str]", cwd: "Optional[str]", timeout: float) -> "Optional[str]":
    env = dict(os.environ)
    env["GIT_OPTIONAL_LOCKS"] = "0"
    try:
        p = subprocess.run(
            ["git"] + args,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if p.returncode != 0:
        return None
    return p.stdout.decode("utf-8", errors="replace")


def head_commit(cwd: "Optional[str]" = None, timeout: float = 2.0) -> "Optional[dict]":
    """Return {repo, branch, hash, message} for HEAD, or None on any problem."""
    log = _git(["-c", "log.showSignature=false", "log", "-1", "--no-show-signature", "--format=%h%x00%s"], cwd, timeout)
    if log is None:
        return None
    h, sep, subject = log.rstrip("\r\n").partition("\x00")
    if not sep or not h:
        return None
    rev = _git(["rev-parse", "--show-toplevel", "--abbrev-ref", "HEAD"], cwd, timeout)
    if rev is None:
        return None
    lines = rev.splitlines()
    if len(lines) < 2 or not lines[0] or not lines[1]:
        return None
    repo = os.path.basename(lines[0].rstrip("/")) or lines[0]
    return {"repo": repo, "branch": lines[1], "hash": h, "message": subject}
