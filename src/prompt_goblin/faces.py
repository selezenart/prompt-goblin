"""Faces, colours and prompt-segment rendering (data + pure functions)."""
from __future__ import annotations

ESC = "\x1b"
BADGE_COLOR = "31"

FACES = {
    "ok": {"face": "(o . o)", "color": "32"},
    "happy": {"face": "(^ v ^)", "color": "92"},
    "love": {"face": "(^ 3 ^)~", "color": "95"},
    "sad": {"face": "(; _ ;)", "color": "34"},
    "panic": {"face": "(O _ O)!", "color": "91"},
    "sleepy": {"face": "(- . -) z", "color": "36"},
    "snort": {"face": "(o . O)*snort*", "color": "33"},
    # Garden glance: display keys only (never moods, never persisted).
    "glance_happy_right": {"face": "( ^ v ^)", "color": "92"},
    "glance_happy_left": {"face": "(^ v ^ )", "color": "92"},
    "glance_worry_right": {"face": "( o ~ o)", "color": "33"},
    "glance_worry_left": {"face": "(o ~ o )", "color": "33"},
    "glance_ok_right": {"face": "( o . o)", "color": "32"},
    "glance_ok_left": {"face": "(o . o )", "color": "32"},
}

PET_LINES = (
    "(^ 3 ^)~ the goblin leans into your hand.",
    "(^ v ^) the goblin purrs. Goblins do that.",
    "(^ 3 ^)~ the goblin approves of this petting.",
)

FEED_LINES = (
    "(^ v ^) nom nom. The goblin eats a stray semicolon.",
    "(^ 3 ^)~ the goblin gobbles it up and wants more.",
    "(o . o) crunch. The goblin says thanks.",
)


def escape_text(text: str, shell: str) -> str:
    if shell == "zsh":
        return text.replace("%", "%%")
    return text.replace("\\", "\\\\").replace("$", "\\$").replace("`", "\\`")


def _wrap(text: str, sgr: str, shell: str) -> str:
    start = "%s[%sm" % (ESC, sgr)
    end = "%s[0m" % ESC
    if shell == "zsh":
        return "%{" + start + "%}" + text + "%{" + end + "%}"
    return "\\[" + start + "\\]" + text + "\\[" + end + "\\]"


def _entry(display: str) -> dict:
    return FACES.get(display) or FACES["ok"]


def render(display: str, badge: "Optional[int]", shell: str, color: bool) -> str:
    shell = "zsh" if shell == "zsh" else "bash"
    entry = _entry(display)
    face = escape_text(entry["face"], shell)
    out = ""
    if badge is not None:
        b = escape_text("[%d]" % badge, shell)
        out = (_wrap(b, BADGE_COLOR, shell) if color else b) + " "
    out += _wrap(face, entry["color"], shell) if color else face
    return out


def render_plain(display: str, badge: "Optional[int]") -> str:
    face = _entry(display)["face"]
    if badge is not None:
        return "[%d] %s" % (badge, face)
    return face
