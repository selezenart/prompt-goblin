import pytest

from prompt_goblin import faces, mood

KEYS = ["glance_%s_%s" % (k, s) for k in ("happy", "worry", "ok") for s in ("right", "left")]
EXPECT = {
    "glance_happy_right": ("( ^ v ^)", "92"),
    "glance_happy_left": ("(^ v ^ )", "92"),
    "glance_worry_right": ("( o ~ o)", "33"),
    "glance_worry_left": ("(o ~ o )", "33"),
    "glance_ok_right": ("( o . o)", "32"),
    "glance_ok_left": ("(o . o )", "32"),
}


@pytest.mark.parametrize("key", KEYS)
def test_glance_face_entries(key):
    e = faces.FACES[key]
    assert (e["face"], e["color"]) == EXPECT[key]
    assert len(e["face"]) == 8 and e["face"].isascii()
    assert e["color"].isdigit()


def test_glance_not_moods():
    assert not set(KEYS) & set(mood.MOODS)


@pytest.mark.parametrize("disp", ["ok", "happy", "love"])
@pytest.mark.parametrize("side", ["right", "left"])
@pytest.mark.parametrize("change,kind", [("grow", "happy"), ("wilt", "worry"),
                                         ("replant", "ok"), ("weird", "ok")])
def test_shown_and_consumed(disp, side, change, kind):
    assert mood.glance_display(disp, change, side) == ("glance_%s_%s" % (kind, side), True)


@pytest.mark.parametrize("disp", ["snort", "sad", "panic", "sleepy"])
def test_kept_pending(disp):
    assert mood.glance_display(disp, "grow", "right") == (disp, False)


@pytest.mark.parametrize("disp", ["ok", "happy", "love", "sad"])
def test_no_pending(disp):
    assert mood.glance_display(disp, None, "left") == (disp, False)


def test_over_tuple():
    assert mood.GLANCE_OVER == ("ok", "happy", "love")


def test_bad_side_defaults_right():
    assert mood.glance_display("ok", "grow", "up")[0] == "glance_happy_right"
