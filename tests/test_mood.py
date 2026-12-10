from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from prompt_goblin import mood as m

SRC = str(Path(__file__).resolve().parent.parent / "src")


def cfg(**kw):
    d = {"idle_minutes": 10, "mood_decay_prompts": 3, "commit_aliases": ["gc", "gcm"],
         "happy_commands": ["make", "cc", "gcc", "pytest", "norminette"], "show_exit_badge": True}
    d.update(kw)
    return m.Cfg.from_dict(d)


C = cfg()


def cmd(code=0, w1="true", w2="", rmrf=False):
    return m.Cmd(code, w1, w2, rmrf)


@pytest.mark.parametrize("c,expect", [
    (cmd(), "ok"),
    (cmd(0, "make"), "happy"),
    (cmd(0, "pytest"), "happy"),
    (cmd(0, "norminette"), "happy"),
    (cmd(0, "git", "push"), "happy"),
    (cmd(0, "git", "commit"), "love"),
    (cmd(0, "gc"), "love"),
    (cmd(0, "gcm"), "love"),
    (cmd(0, "git", "status"), "ok"),
    (cmd(1, "false"), "sad"),
    (cmd(2, "make"), "sad"),
    (cmd(127, "", ""), "sad"),
    (cmd(137), "sad"),
    (cmd(1, "git", "commit"), "sad"),
    (cmd(1, "norminette"), "panic"),
    (cmd(139), "panic"),
    (cmd(0, "rm", "", True), "panic"),
    (cmd(1, "rm", "", True), "panic"),
])
def test_classify_table(c, expect):
    assert m.classify(c, C) == expect


def test_precedence_panic_over_sad():
    assert m.classify(cmd(139, "git", "commit"), C) == "panic"


def test_badge():
    assert m.badge_for(1, True) == 1
    assert m.badge_for(0, True) is None
    assert m.badge_for(1, False) is None
    assert m.badge_for(130, True) is None
    assert m.step("ok", 0, cmd(1, "false"), 0, cfg(show_exit_badge=False)).badge is None
    assert m.step("ok", 0, cmd(1, "false"), 0, C).badge == 1


@pytest.mark.parametrize("code", [130, 146, 148])
def test_signal_exits_no_change(code):
    r = m.step("sad", 1, cmd(code, "sleep"), 9999, C)
    assert (r.mood, r.mood_age, r.display, r.badge, r.changed) == ("sad", 1, "sad", None, False)


def test_trigger_and_changed():
    r = m.step("ok", 0, cmd(1, "false"), 0, C)
    assert (r.mood, r.mood_age, r.display, r.badge, r.changed) == ("sad", 0, "sad", 1, True)
    r = m.step("sad", 1, cmd(1, "false"), 0, C)
    assert (r.mood, r.mood_age, r.changed) == ("sad", 0, False)  # re-trigger resets age


def test_decay_three_prompts():
    mood, age = "ok", 0
    shown = []
    r = m.step(mood, age, cmd(1, "false"), 0, C)
    mood, age = r.mood, r.mood_age
    shown.append(r.display)
    for _ in range(3):
        r = m.step(mood, age, cmd(), 0, C)
        mood, age = r.mood, r.mood_age
        shown.append(r.display)
    assert shown == ["sad", "sad", "sad", "ok"]
    assert r.changed is True


def test_retrigger_resets_age():
    r = m.step("sad", 2, cmd(1, "false"), 0, C)
    assert r.mood_age == 0
    r = m.step(r.mood, r.mood_age, cmd(), 0, C)
    r = m.step(r.mood, r.mood_age, cmd(), 0, C)
    assert r.display == "sad"


def test_no_cmd_idle_is_sleepy_not_persisted():
    r = m.step("happy", 1, None, 600, C)
    assert (r.mood, r.mood_age, r.display, r.badge, r.changed) == ("happy", 1, "sleepy", None, False)
    r = m.step("happy", 1, None, 599, C)
    assert r.display == "happy"


def test_snort_after_idle_for_ok_happy_love():
    r = m.step("ok", 0, cmd(), 600, C)
    assert (r.display, r.mood) == ("snort", "ok")
    r = m.step("ok", 0, cmd(0, "make"), 600, C)
    assert (r.display, r.mood) == ("snort", "happy")
    r = m.step("ok", 0, cmd(0, "git", "commit"), 600, C)
    assert (r.display, r.mood) == ("snort", "love")


@pytest.mark.parametrize("c,mood", [(cmd(1, "false"), "sad"), (cmd(139), "panic"),
                                    (cmd(0, "rm", "", True), "panic")])
def test_panic_sad_beat_snort_after_idle(c, mood):
    r = m.step("ok", 0, c, 9999, C)
    assert (r.display, r.mood) == (mood, mood)
    # wake consumed: next prompt, idle_s small, no snort
    r2 = m.step(r.mood, r.mood_age, cmd(), 1, C)
    assert r2.display != "snort"


def test_snort_after_persisted_sleepy():
    r = m.step("sleepy", 0, cmd(), 1, C)
    assert (r.display, r.mood, r.changed) == ("snort", "ok", True)
    r = m.step("sleepy", 0, cmd(0, "make"), 1, C)
    assert (r.display, r.mood) == ("snort", "happy")
    r = m.step("sleepy", 0, cmd(1, "false"), 1, C)
    assert (r.display, r.mood) == ("sad", "sad")
    # no later snort
    r2 = m.step(r.mood, r.mood_age, cmd(), 1, C)
    assert r2.display == "sad"


def test_exit_127_empty_w1_is_sad():
    r = m.step("ok", 0, cmd(127, "", ""), 0, C)
    assert (r.mood, r.badge) == ("sad", 127)


def test_goblin_neutral():
    r = m.step("sleepy", 0, cmd(0, "goblin", "sleep"), 9999, C)
    assert (r.mood, r.mood_age, r.display, r.changed) == ("sleepy", 0, "sleepy", False)
    r = m.step("love", 1, cmd(0, "goblin", "pet"), 0, C)
    assert (r.mood, r.mood_age, r.display) == ("love", 1, "love")
    r = m.step("ok", 0, cmd(2, "goblin", "bogus"), 0, C)
    assert (r.mood, r.badge) == ("ok", 2)


def test_force():
    r = m.force("love")
    assert (r.mood, r.mood_age, r.display, r.changed) == ("love", 0, "love", True)
    assert m.force("sleepy").mood == "sleepy"


def test_cfg_from_dict_defaults_and_bad_types():
    c = m.Cfg.from_dict({})
    assert c.idle_s == 600 and c.decay_prompts == 3 and c.show_exit_badge is True
    assert "gc" in c.commit_aliases and "make" in c.happy_commands
    c = m.Cfg.from_dict({"idle_minutes": "x", "happy_commands": 5, "show_exit_badge": "no"})
    assert c.idle_s == 600 and "make" in c.happy_commands and c.show_exit_badge is True
    assert m.Cfg.from_dict({"idle_minutes": 2}).idle_s == 120


def test_custom_alias_and_happy():
    c = cfg(commit_aliases=["ship"], happy_commands=["npm"])
    assert m.classify(cmd(0, "ship"), c) == "love"
    assert m.classify(cmd(0, "gc"), c) == "ok"
    assert m.classify(cmd(0, "npm"), c) == "happy"


def test_import_purity():
    code = ("import sys; sys.path.insert(0,%r); import prompt_goblin.mood; "
            "print('typing' in sys.modules, 'dataclasses' in sys.modules)" % SRC)
    out = subprocess.check_output([sys.executable, "-I", "-c", code]).decode().strip()
    assert out == "False False"
