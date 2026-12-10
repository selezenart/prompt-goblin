from __future__ import annotations

import pytest

from prompt_goblin import faces

MOODS = ("ok", "happy", "love", "sad", "panic", "sleepy", "snort")
TABLE = {
    "ok": "(o . o)", "happy": "(^ v ^)", "love": "(^ 3 ^)~", "sad": "(; _ ;)",
    "panic": "(O _ O)!", "sleepy": "(- . -) z", "snort": "(o . O)*snort*",
}
E = "\x1b"


@pytest.mark.parametrize("mood", MOODS)
def test_plain_and_nocolor(mood):
    assert faces.render_plain(mood, None) == TABLE[mood]
    assert faces.render(mood, None, "bash", False) == TABLE[mood]
    assert faces.render(mood, None, "zsh", False) == TABLE[mood].replace("%", "%%")


@pytest.mark.parametrize("mood", MOODS)
def test_color_zsh(mood):
    c = faces.FACES[mood]["color"]
    want = "%{" + E + "[" + c + "m%}" + TABLE[mood] + "%{" + E + "[0m%}"
    assert faces.render(mood, None, "zsh", True) == want


@pytest.mark.parametrize("mood", MOODS)
def test_color_bash_escaped(mood):
    c = faces.FACES[mood]["color"]
    face = TABLE[mood].replace("\\", "\\\\").replace("$", "\\$").replace("`", "\\`")
    assert faces.render(mood, None, "bash", True) == "\\[%s[%sm\\]%s\\[%s[0m\\]" % (E, c, face, E)


def test_badge_placement():
    assert faces.render("sad", 2, "zsh", False) == "[2] (; _ ;)"
    assert faces.render_plain("sad", 2) == "[2] (; _ ;)"
    s = faces.render("sad", 1, "bash", True)
    assert s.startswith("\\[%s[31m\\][1]\\[%s[0m\\] " % (E, E))
    assert s.endswith("(; _ ;)\\[%s[0m\\]" % E)


def test_no_escapes_in_plain():
    assert E not in faces.render_plain("panic", 139)


def test_escape_text():
    assert faces.escape_text("50%", "zsh") == "50%%"
    assert faces.escape_text("a\\b$c`d", "bash") == "a\\\\b\\$c\\`d"
    assert faces.escape_text("a\\b$c`d%", "zsh") == "a\\b$c`d%%"


def test_unknown_mood_and_shell():
    assert faces.render("nope", None, "zsh", False) == "(o . o)"
    assert faces.render_plain("nope", 3) == "[3] (o . o)"
    assert faces.render("ok", None, "fish", True) == faces.render("ok", None, "bash", True)


def test_lines():
    assert faces.PET_LINES and faces.FEED_LINES
