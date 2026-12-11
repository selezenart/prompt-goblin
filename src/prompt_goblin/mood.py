"""Pure mood engine (design 3.1 and 5). No I/O, no imports besides __future__."""
from __future__ import annotations

MOODS = ("ok", "happy", "love", "sad", "panic", "sleepy", "snort")
PRECEDENCE = ("panic", "sad", "love", "happy", "ok")
GLANCE_OVER = ("ok", "happy", "love")
_GLANCE_KIND = {"grow": "happy", "wilt": "worry"}
SIGNAL_EXITS = frozenset({130, 146, 148})

_DEF_HAPPY = ("make", "cc", "gcc", "pytest", "norminette")
_DEF_ALIASES = ("gc", "gcm")


def _num(v, default):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return default
    if v != v or v in (float("inf"), float("-inf")) or v <= 0:
        return default
    return v


def _strset(v, default):
    if isinstance(v, (list, tuple, set, frozenset)):
        return frozenset(x for x in v if isinstance(x, str))
    return frozenset(default)


class Cfg(object):
    __slots__ = ("idle_s", "decay_prompts", "happy_commands", "commit_aliases", "show_exit_badge")

    def __init__(self, idle_s: float, decay_prompts: int, happy_commands: frozenset,
                 commit_aliases: frozenset, show_exit_badge: bool) -> None:
        self.idle_s = idle_s
        self.decay_prompts = decay_prompts
        self.happy_commands = happy_commands
        self.commit_aliases = commit_aliases
        self.show_exit_badge = show_exit_badge

    @classmethod
    def from_dict(cls, d: dict) -> "Cfg":
        if not isinstance(d, dict):
            d = {}
        show = d.get("show_exit_badge", True)
        return cls(
            _num(d.get("idle_minutes"), 10) * 60,
            int(_num(d.get("mood_decay_prompts"), 3)) or 3,
            _strset(d.get("happy_commands"), _DEF_HAPPY),
            _strset(d.get("commit_aliases"), _DEF_ALIASES),
            show if isinstance(show, bool) else True,
        )


class Cmd(object):
    __slots__ = ("exit_code", "w1", "w2", "rmrf")

    def __init__(self, exit_code: int, w1: str, w2: str, rmrf: bool) -> None:
        self.exit_code = exit_code
        self.w1 = w1
        self.w2 = w2
        self.rmrf = rmrf


class Result(object):
    __slots__ = ("mood", "mood_age", "display", "badge", "changed")

    def __init__(self, mood, mood_age, display, badge, changed) -> None:
        self.mood = mood
        self.mood_age = mood_age
        self.display = display
        self.badge = badge
        self.changed = changed

    def __eq__(self, other):
        if not isinstance(other, Result):
            return NotImplemented
        return all(getattr(self, s) == getattr(other, s) for s in self.__slots__)

    def __repr__(self):
        return "Result(%s)" % ", ".join("%s=%r" % (s, getattr(self, s)) for s in self.__slots__)


def classify(cmd: Cmd, cfg: Cfg) -> str:
    c = cmd.exit_code
    if cmd.rmrf or c == 139 or (cmd.w1 == "norminette" and c != 0):
        return "panic"
    if c != 0:
        return "sad"
    if (cmd.w1 == "git" and cmd.w2 == "commit") or cmd.w1 in cfg.commit_aliases:
        return "love"
    if cmd.w1 in cfg.happy_commands or (cmd.w1 == "git" and cmd.w2 == "push"):
        return "happy"
    return "ok"


def badge_for(exit_code: int, show: bool) -> "Optional[int]":
    if show and exit_code != 0 and exit_code not in SIGNAL_EXITS:
        return exit_code
    return None


def step(prev_mood: str, prev_age: int, cmd: "Optional[Cmd]", idle_s: float, cfg: Cfg) -> Result:
    if cmd is None:
        display = "sleepy" if idle_s >= cfg.idle_s else prev_mood
        return Result(prev_mood, prev_age, display, None, False)
    if cmd.exit_code in SIGNAL_EXITS:
        return Result(prev_mood, prev_age, prev_mood, None, False)
    badge = badge_for(cmd.exit_code, cfg.show_exit_badge)
    if cmd.w1 == "goblin":
        return Result(prev_mood, prev_age, prev_mood, badge, False)
    woke = idle_s >= cfg.idle_s or prev_mood == "sleepy"
    trig = classify(cmd, cfg)
    if trig != "ok":
        mood, age = trig, 0
    elif prev_mood == "sleepy":
        mood, age = "ok", 0
    else:
        age = prev_age + 1
        if age >= cfg.decay_prompts:
            mood, age = "ok", 0
        else:
            mood = prev_mood
    display = "snort" if woke and trig in ("ok", "happy", "love") else mood
    return Result(mood, age, display, badge, mood != prev_mood)


def force(mood: str) -> Result:
    return Result(mood, 0, mood, None, True)


def glance_display(display: str, change: "Optional[str]", side: str) -> "Tuple[str, bool]":
    """(new display, consumed). Shows the glance only over ok/happy/love; otherwise keeps it pending."""
    if change is None or display not in GLANCE_OVER:
        return display, False
    side = "left" if side == "left" else "right"
    return "glance_%s_%s" % (_GLANCE_KIND.get(change, "ok"), side), True
