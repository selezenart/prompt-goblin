"""T26a: `goblin status` forms (sprite, text face, plain), real CLI in a pty. Isolated HOME/XDG, no real files."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pexpect = pytest.importorskip("pexpect")

REAL = Path(sys.executable).parent / "goblin"
CSI = re.compile(r"\x1b\[[0-9;]*m")
FACE_OK = "(o . o)"


@pytest.fixture
def env(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    e = {
        "HOME": str(home), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "TERM": "xterm-256color",
        "PYTHONUTF8": "1",
        "XDG_STATE_HOME": str(tmp_path / "state"), "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_DATA_HOME": str(tmp_path / "data"), "USELESS_FRIENDS_EVENTS": str(tmp_path / "events.jsonl"),
        "GIT_CEILING_DIRECTORIES": str(tmp_path),
    }
    e["_cwd"] = str(cwd)
    return e


def pty(env, argv=None, cols=100, drop=(), encoding="utf-8"):
    e = {k: v for k, v in env.items() if k != "_cwd" and k not in drop}
    argv = argv or [str(REAL), "status"]
    child = pexpect.spawn(argv[0], argv[1:], env=e, cwd=env["_cwd"], encoding=encoding,
                          dimensions=(40, cols), timeout=30)
    out = child.read()
    child.close()
    assert child.exitstatus == 0
    return out.replace("\r\n", "\n")


def rows_of(out):
    return out.split("\n")


def is_sprite(out):
    return "\u2580" in out or "\u2584" in out


def test_form_a_256_colours(env):
    out = pty(env)
    assert re.search(r"38;5;\d+", out) and "38;2" not in out and "48;2" not in out
    lines = rows_of(out)
    plain = [CSI.sub("", ln) for ln in lines]
    assert re.match(r"^.{16}  mood      ok \(age 0\)$", plain[3])
    assert re.match(r"^.{16}  counters  commands=0 ", plain[4])
    assert plain[8] == "last events: none"
    assert FACE_OK not in out
    assert len(CSI.sub("", lines[0])) == 16 and len([ln for ln in plain if ln]) <= 17
    assert all(ln.endswith("\x1b[0m") for ln in lines[:3] + lines[5:8])


def test_form_a_24_bit(env):
    env["COLORTERM"] = "truecolor"
    out = pty(env)
    assert "38;2;" in out and "38;5;" not in out and "48;5;" not in out


def test_sprite_follows_the_stored_mood(env):
    assert not CSI.sub("", rows_of(pty(env))[0]).strip()
    pty(env, [str(REAL), "sleep"])
    out = pty(env)
    assert "48;5;146" in rows_of(out)[0], "sleepy shows the z in the top row (whole cells, background colour)"
    assert "sleepy (age" in CSI.sub("", out)


NO_SPRITE = [
    ("no_color", {"NO_COLOR": "1"}, ()),
    ("dumb_with_colorterm", {"TERM": "dumb", "COLORTERM": "truecolor"}, ()),
    ("term_unset", {"COLORTERM": "truecolor"}, ("TERM",)),
    ("term_empty", {"TERM": ""}, ()),
    ("sixteen_colours", {"TERM": "xterm"}, ()),
    ("linux_console", {"TERM": "linux"}, ()),
    ("screen_ignores_colorterm", {"TERM": "screen", "COLORTERM": "truecolor"}, ()),
    ("kitty_no_colorterm", {"TERM": "xterm-kitty"}, ()),
]


@pytest.mark.parametrize("name,extra,drop", NO_SPRITE, ids=[c[0] for c in NO_SPRITE])
def test_form_b_text_face(env, name, extra, drop):
    env.update(extra)
    out = pty(env, drop=drop)
    assert not is_sprite(out) and "\x1b" not in out
    lines = rows_of(out)
    assert lines[0] == "mood      ok (age 0)  " + FACE_OK
    assert lines[1].startswith("counters  commands=0")
    assert lines[2] == "last events: none"


def test_form_b_when_config_says_color_false(env, tmp_path):
    cfg = tmp_path / "config" / "prompt-goblin"
    cfg.mkdir(parents=True)
    (cfg / "config.toml").write_text("color = false\n")
    out = pty(env)
    assert not is_sprite(out) and rows_of(out)[0].endswith(FACE_OK)
    # a change counts at once
    (cfg / "config.toml").write_text("color = true\n")
    assert is_sprite(pty(env))


def test_width_boundary(env):
    wide = pty(env, cols=200)
    assert is_sprite(wide)
    need = 18 + max(len(CSI.sub("", ln)) - 18 for ln in rows_of(wide)[3:5])
    assert is_sprite(pty(env, cols=need))
    narrow = pty(env, cols=need - 1)
    assert not is_sprite(narrow) and rows_of(narrow)[0].endswith(FACE_OK)


def test_form_c_pipe_is_byte_for_byte_plain(env, tmp_path):
    e = {k: v for k, v in env.items() if k != "_cwd"}
    e["COLORTERM"] = "truecolor"
    r = subprocess.run([str(REAL), "status"], env=e, cwd=env["_cwd"], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=60)
    expected = (
        "mood      ok (age 0)\n"
        "counters  commands=0 fails=0 commits=0 pets=0\n"
        "last events: none\n"
        "events    %s\n"
        "config    %s\n"
        "state     %s\n" % (tmp_path / "events.jsonl", tmp_path / "config" / "prompt-goblin" / "config.toml",
                            tmp_path / "state" / "prompt-goblin" / "state.json"))
    assert r.returncode == 0 and r.stderr == "" and r.stdout == expected


def test_broken_sprite_data_gives_the_plain_text(env):
    code = ("import sys; from prompt_goblin import sprites, cli; sprites.FIXED = (('x',),); "
            "cli.main(['status'])")
    out = pty(env, [sys.executable, "-c", code])
    assert not is_sprite(out) and "\x1b" not in out
    assert rows_of(out)[0] == "mood      ok (age 0)" and rows_of(out)[1].startswith("counters  ")


def test_status_creates_nothing(env, tmp_path):
    env["COLORTERM"] = "truecolor"
    pty(env)
    for name in ("state", "config", "data", "events.jsonl"):
        assert not (tmp_path / name).exists(), name


def _emoji_event(tmp_path):
    ev = {"v": 1, "source": "prompt-goblin", "ts": "2026-12-20T10:00:00+01:00", "event": "command",
          "data": {"name": "git commit -m \U0001F600 caf\u00e9", "exit_code": 0, "duration_ms": 5}}
    (tmp_path / "events.jsonl").write_text(json.dumps(ev) + "\n", encoding="utf-8")


# PYTHONIOENCODING needs no installed locale, so these two also run on Linux CI.
def test_latin1_stdout_in_a_terminal_gives_text_face_and_prints_the_emoji_event(env, tmp_path):
    env["PYTHONIOENCODING"] = "latin-1"
    _emoji_event(tmp_path)
    out = pty(env, encoding="latin-1")
    assert not is_sprite(out) and rows_of(out)[0] == "mood      ok (age 0)  " + FACE_OK
    assert "last events (1):" in out and "git commit -m ? caf\u00e9" in out


def test_latin1_pipe_prints_the_emoji_event_without_a_face(env, tmp_path):
    env["PYTHONIOENCODING"] = "latin-1"
    _emoji_event(tmp_path)
    e = {k: v for k, v in env.items() if k != "_cwd"}
    r = subprocess.run([str(REAL), "status"], env=e, cwd=env["_cwd"], capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=60)
    out = r.stdout.decode("latin-1")
    assert r.returncode == 0 and r.stderr == b""
    assert out.startswith("mood      ok (age 0)\n") and "git commit -m ? caf\u00e9" in out


LATIN1 = "en_SG.ISO8859-1"


def _have_latin1_locale():
    try:
        return LATIN1 in subprocess.run(["locale", "-a"], capture_output=True, text=True).stdout.split()
    except OSError:
        return False


@pytest.mark.skipif(not _have_latin1_locale(), reason="needs a Latin-1 locale")
def test_latin1_locale_gives_text_face_and_emoji_event_still_prints(env, tmp_path):
    env.pop("PYTHONUTF8")
    env["LC_ALL"] = LATIN1
    out = pty(env, encoding="latin-1")
    assert not is_sprite(out) and rows_of(out)[0].endswith(FACE_OK)
    _emoji_event(tmp_path)
    out = pty(env, encoding="latin-1")
    assert "last events (1):" in out and "?" in out and "caf" in out
    assert re.search(r"^mood\s+ok", out, re.M)
