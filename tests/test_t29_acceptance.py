"""T29a tester gaps: a realistic session, two terminals, the wake on disk, narrow/NO_COLOR, the decoded "z",
the animation in sleepy, and Python 3.9. Reuses the helpers of test_t29_redraw.py. Children are closed and
reaped in finally blocks; no exact timing.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from test_t29_redraw import (BASH, MARK, PRINTED, SHELLS, Real, events, goblin, leftovers, make_env, pexpect, pics,
                             set_state, state_file)

assert pexpect
SRC = str(Path(__file__).resolve().parent.parent / "src")
MOOD_RE = re.compile(r"mood      (\w+)")


def moods(out):
    return MOOD_RE.findall(out)


def stored(tmp):
    return json.loads(state_file(tmp).read_text())["mood"]


def init_repo(tmp):
    w = tmp / "work"
    w.mkdir(exist_ok=True)
    env = make_env(tmp)
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    for a in (["init", "-q", "."], ["config", "user.name", "t"], ["config", "user.email", "nobody"]):
        subprocess.run(["git"] + a, cwd=str(w), env=env, check=True, capture_output=True, timeout=20)


@pytest.mark.parametrize("shell", PRINTED)
def test_realistic_session_each_picture_has_the_stored_mood(tmp_path, shell):
    init_repo(tmp_path)
    t = Real(tmp_path, shell, greet=True)
    seen = []
    try:
        assert moods(t.first) == ["ok"]                               # the greeting only
        t.enter()                            # T31: in zsh the moving greeting redraws until the first Enter,
        if shell == "zsh": t.child.expect_exact(MARK)  # and Enter prints the prompt twice: take the second one too
        for line in ("false", "false", "true", "true", "true", "goblin pet", "goblin feed", "goblin sleep",
                     "git commit -q --allow-empty -m x"):
            out = t.cmd_out(line)
            m = moods(out)
            assert len(m) <= 1, (line, m)                             # never two pictures for one prompt
            if m:
                assert m[0] == stored(tmp_path), (line, m)            # the picture shows the stored mood
            seen.append(m)
        seen.append(moods(t.enter()))
        t.child.send("\x03")                                          # Ctrl-C at an empty prompt
        t.child.expect_exact(MARK)
        seen.append(moods(t.child.before))
    finally:
        t.close()
    assert seen == [["sad"], [], [], [], ["ok"], ["love"], [], ["sleepy"], ["love"], [], []]
    assert leftovers(tmp_path) == []


@pytest.mark.parametrize("shell", PRINTED)
def test_wake_in_a_new_terminal_makes_the_others_draw_ok_once(tmp_path, shell):
    a = Real(tmp_path, shell)
    try:
        b = Real(tmp_path, shell)
        try:
            assert moods(a.cmd_out("false")) == ["sad"]
            c = Real(tmp_path, shell, greet=True)                     # wakes the shared goblin
            try:
                assert moods(c.first) == ["ok"] and stored(tmp_path) == "ok"
                assert moods(a.cmd_out("true")) == ["ok"]             # a showed sad: ok is new for it
                assert moods(b.cmd_out("true")) == []                 # b showed ok and still has ok
                assert moods(a.cmd_out("true")) == []
            finally:
                c.close()
        finally:
            b.close()
    finally:
        a.close()
    assert leftovers(tmp_path) == []


@pytest.mark.parametrize("shell", SHELLS)
def test_new_terminal_after_sad_writes_one_mood_event_and_a_fresh_one_writes_none(tmp_path, shell):
    set_state(tmp_path, "sad", 2)
    n = len(events(tmp_path))
    t = Real(tmp_path, shell, greet=True)
    try:
        assert moods(t.first) == ["ok"]
    finally:
        t.close()
    assert [(e["event"], e["data"]) for e in events(tmp_path)[n:]] == [("mood", {"mood": "ok"})]
    f = state_file(tmp_path)
    before = (f.read_bytes(), f.stat().st_mtime_ns, len(events(tmp_path)))
    t = Real(tmp_path, shell, greet=True)                             # already ok/0: nothing is written
    try:
        assert moods(t.first) == ["ok"]
    finally:
        t.close()
    assert (f.read_bytes(), f.stat().st_mtime_ns, len(events(tmp_path))) == before
    assert leftovers(tmp_path) == []


@pytest.mark.parametrize("shell,how", [(sh, "narrow") for sh in PRINTED])     # zsh: test_t32_transient (real fallbacks)
def test_fallbacks_draw_one_text_picture_without_cells(tmp_path, shell, how):
    extra = {"NO_COLOR": "1"} if how == "no_color" else None
    t = Real(tmp_path, shell, extra=extra, dim=(24, 20) if how == "narrow" else (24, 200))
    try:
        out = t.cmd_out("false")
        assert moods(out) == ["sad"] and "\u2584" not in out and "Traceback" not in out
        assert pics(t.cmd_out("false")) == 0
    finally:
        t.close()
    assert leftovers(tmp_path) == []


def cells(text, nrows=4):
    """First `nrows` sprite rows of a drawn picture as lists of (char, sgr-state) per cell."""
    rows = []
    for line in text.replace("\r", "").split("\n"):
        if "\x1b[" not in line:
            continue
        row, sgr, i = [], "", 0
        while i < len(line) and len(row) < 16:
            m = re.match(r"\x1b\[([0-9;]*)m", line[i:])
            if m:
                sgr = "" if m.group(1) in ("", "0") else m.group(1)
                i += m.end()
                continue
            row.append((line[i], sgr))
            i += 1
        if len(row) == 16:
            rows.append(row)
    return rows[:nrows]


@pytest.mark.parametrize("term,color", (("xterm-256color", {}), ("xterm-256color", {"COLORTERM": "truecolor"})))
def test_decoded_sleepy_z_has_only_whole_cells(tmp_path, term, color):
    set_state(tmp_path, "sleepy", 0)
    env = make_env(tmp_path, extra=dict(color, TERM=term))
    child = pexpect.spawn(str(__import__("goblin_bin").GOBLIN), ["status", "--brief"], env=env,
                          cwd=str(tmp_path / "work"), encoding="utf-8", dimensions=(24, 200), timeout=20)
    try:
        child.expect(pexpect.EOF)
        out = child.before
    finally:
        child.close(force=True)
    rows = cells(out)
    assert len(rows) == 4 and "sleepy" in out
    for y, row in enumerate(rows):
        for x in range(13, 16):
            ch, sgr = row[x]
            assert ch != "\u2584", (y, x)                             # no half block
            assert "7" not in sgr.split(";")[:2], (y, x)                # no reverse video (top-only pixel)
    z = [(y, x) for y, row in enumerate(rows[:2]) for x in range(13, 16) if row[x][1]]    # cell rows 0-1 = y 0-3
    assert z == [(0, 13), (0, 14), (1, 14), (1, 15)]                  # two whole-cell steps, nothing else


def test_animate_still_works_in_sleepy(tmp_path):
    set_state(tmp_path, "sleepy", 0)
    env = make_env(tmp_path)
    child = pexpect.spawn(str(__import__("goblin_bin").GOBLIN), ["status", "--animate"], env=env,
                          cwd=str(tmp_path / "work"), encoding="utf-8", dimensions=(40, 200), timeout=20)
    try:
        child.expect("sleepy")                                        # the first frame is on screen
        child.send("\x03")                                            # Ctrl-C ends it
        child.expect(pexpect.EOF)
        out = child.before
    finally:
        child.close(force=True)
    assert child.exitstatus == 0 and "\x1b[?25h" in out and "Traceback" not in out


def test_python39_prompt_mood_line_and_status_wake(tmp_path):
    py = "/usr/bin/python3"
    if not os.path.exists(py):
        pytest.skip("no /usr/bin/python3")
    set_state(tmp_path, "sad", 2)
    env = make_env(tmp_path, extra={"PYTHONPATH": SRC, "PYTHONDONTWRITEBYTECODE": "1"})
    env["PATH"] = "/usr/bin:/bin"

    def run(code):
        return subprocess.run([py, "-I", "-c", "import sys; sys.path.insert(0, %r); from prompt_goblin import cli; "
                               "sys.exit(cli.main(%s))" % (SRC, code)], env=env, cwd=str(tmp_path / "work"),
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

    r = run("['prompt','--shell=zsh','--no-cmd','--mood-line']")
    assert r.returncode == 0 and r.stderr == "" and r.stdout.split("\n")[2] == "sad"
    r = run("['status','--brief','--wake']")
    assert r.returncode == 0 and r.stderr == "" and r.stdout.startswith("mood      ok") and stored(tmp_path) == "ok"
