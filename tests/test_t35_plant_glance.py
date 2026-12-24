"""T35: the pixel goblin looks at commit-garden's plant (faces, moves, `prompt --head`, and the moving goblin in a real zsh)."""
from __future__ import annotations

import time

import pytest

from prompt_goblin import animate, faces, sprites
from test_r11_glance_e2e import append, garden
from test_t29_redraw import goblin as run_goblin, set_state
from test_t34_start_stop import Sh, zsh_only

NAMES = [n for n in faces.FACES if n.startswith("glance_")]


def test_every_text_glance_has_a_pixel_face_and_a_move():
    assert len(NAMES) == 6
    for n in NAMES:
        assert n in sprites.TERMINAL_FACES and n in animate.MOVES
    drawn = {tuple(sprites.rows(n, 24)) for n in NAMES} | {tuple(sprites.rows(m, 24)) for m in sprites.FACES}
    assert len(drawn) == 6 + len(sprites.FACES)                  # all different from each other and from the moods


@pytest.mark.parametrize("kind", ["happy", "worry", "ok"])
def test_left_is_the_mirror_of_right_and_pupils_face_the_plant(kind):
    right, left = (sprites._grid("glance_%s_%s" % (kind, s)) for s in ("right", "left"))
    assert [row[::-1] for row in right] == left
    for grid, order in ((right, [sprites.WHITE, sprites.INK, sprites.INK]), (left, [sprites.INK, sprites.INK, sprites.WHITE])):
        for y in (6, 7):
            eyes = [c for c in grid[y][3:13] if c in (sprites.WHITE, sprites.INK)]
            assert eyes == order * 2


@pytest.mark.parametrize("name", NAMES)
def test_moves_keep_the_eyes_on_the_plant_most_of_the_time(name):
    loop = animate.MOVES[name]
    assert len(loop) == 2 and loop[0][0] >= 7 and loop[0][1] is None
    assert all(right == 0 for *_x, right in loop)
    assert animate.frame(name, 256, 0)[0] != animate.frame(name, 256, loop[0][0])[0]


def head_mood(tmp, *extra, flag="--head"):
    r = run_goblin(tmp, "prompt", "--shell=zsh", "--exit=0", "--w1=true", "--w2=", "--idle-s=0", flag, *extra)
    return r.stdout.split("\n")[2]


def test_head_names_the_glance_once_and_mood_line_never(tmp_path):
    set_state(tmp_path, "ok", 0)
    head_mood(tmp_path)
    append(tmp_path, garden("grow"))
    assert head_mood(tmp_path) == "glance_happy_right"
    assert head_mood(tmp_path) == "ok"
    append(tmp_path, garden("wilt"))
    assert head_mood(tmp_path, flag="--mood-line") == "ok"       # bash redraws on a change of the stored mood only
    assert "mood      ok" in run_goblin(tmp_path, "status").stdout


@zsh_only
def test_moving_goblin_looks_at_the_plant_for_one_prompt(tmp_path):
    with Sh(tmp_path, autostart=True, mood="ok") as s:
        def shown():
            s.run('print -r -- "M=$__goblin_mood" > $ZDOTDIR/m; print -r -- "$#__goblin_ld" >> $ZDOTDIR/m')
            return (tmp_path / "zdot" / "m").read_text().split()

        s.run("true")
        time.sleep(0.5)
        s.run("true")
        for change, want in (("grow", "glance_happy_right"), ("wilt", "glance_worry_right")):
            s.burst(1.0)                                         # `run` returns before the prompt has read the log
            append(tmp_path, garden(change))
            s.run("true")
            assert s.burst(2.5) > 200                            # he moves while he looks
            assert shown() == ["M=" + want, "2"]                 # the frames of that face were on screen
            assert shown() == ["M=ok", "2"]                      # the next prompt: the usual mood
