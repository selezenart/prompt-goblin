# Test report: T29a (build/round-19, redraw on mood change, wake, whole-cell "z")

Verdict: **PASS** (no bugs found)

Method: real `.venv/bin/goblin`; real zsh (/bin/zsh) and bash 3.2.57 (/bin/bash, the only bash on this machine; PATH bash is the same file); pexpect ptys; `greet = true`, `redraw = true`, `set -u` and `set -e` in the rc file during init; HOME, ZDOTDIR, XDG_*, USELESS_FRIENDS_EVENTS isolated in temp dirs. New tests: `tests/test_t29_acceptance.py` (13 tests, 13 passed, about 9.5 s alone). The full suite was not run (owner/other run in progress). Existing `tests/test_t29_redraw.py` was read, not edited.

| # | Item | Test / evidence | Result |
|---|---|---|---|
| 1 | Realistic session in zsh and bash: `false`, `false`, `true` x3, `goblin pet`, `goblin feed`, `goblin sleep`, `git commit` in a temp repo, empty Enter, Ctrl-C | `test_realistic_session_each_picture_has_the_stored_mood[zsh/bash]`: pictures per step = sad, -, -, -, ok, love, - (feed: love to love, mood unchanged), sleepy, love, -, - = 6 pictures; never two for one prompt; each picture's mood equals `state.json` mood at that moment; greeting drew one `ok` | pass |
| 2 | Two terminals: wake in one, what the other draws | `test_wake_in_a_new_terminal_makes_the_others_draw_ok_once`: A fails (sad); C opens with greet, wakes to ok; A's next command draws `ok` once and then nothing; B (showed ok) draws nothing | pass |
| 3 | New terminal after stored `sad` greets `ok`, writes one `mood` event | `test_new_terminal_after_sad_writes_one_mood_event...`: one picture `ok`; new events = exactly `[mood {mood: ok}]` | pass |
| 4 | `--wake` on ok/0 leaves `state.json` bytes and mtime unchanged | pty greeting in a new terminal with ok/0: bytes, mtime_ns, event count equal (plus subprocess version already in test_t29_redraw) | pass |
| 5 | Redraw off: prompt output and stub log as before | Manual: stub log with redraw off is only `prompt --shell=X --no-cmd`, then `record ...`, `prompt --shell=X --exit=.. --w1=.. --w2= --idle-s=0 --tty=..`; no `--mood-line`, no `status`. Also test_t29_redraw `test_redraw_off_*`, `test_real_redraw_off_draws_nothing` | pass |
| 6 | Narrow window (20 cols) and NO_COLOR fallbacks | `test_fallbacks_draw_one_text_picture_without_cells[zsh/bash narrow, zsh no_color]`: one text picture `mood ... sad`, no half block, none on the second `false`. NO_COLOR in bash not run (same code path, trimmed for time) | pass |
| 7 | New "z": decode the sleepy sprite | `test_decoded_sleepy_z_has_only_whole_cells[256 colours, truecolor]`: parsed real `status --brief` output; no U+2584 and no reverse-video cell in cell rows 0-3, x13-15; coloured cells in rows 0-1 are exactly (0,13),(0,14),(1,14),(1,15) | pass |
| 8 | `goblin status --animate` in sleepy | `test_animate_still_works_in_sleepy`: first frame shows, Ctrl-C, exit 0, cursor shown again, no traceback | pass |
| 9 | Python 3.9.6 (/usr/bin/python3, PYTHONPATH=src, no bytecode, no installs) | `test_python39_prompt_mood_line_and_status_wake`: `cli.main(['prompt','--shell=zsh','--no-cmd','--mood-line'])` rc 0, empty stderr, third line `sad`; `cli.main(['status','--brief','--wake'])` rc 0, `mood      ok`, stored mood ok | pass |
| 10 | Per-prompt cost, redraw on and mood unchanged vs off (median of 20 `true`, pty round trip, 3 rounds each) | zsh off 51/53/53 ms, on 51/53/52 ms; bash off 55/59/55 ms, on 54/54/54 ms. Differences are 0-1 ms | pass |
| 11 | Children reaped, nothing left running | each test ends with `leftovers(tmp) == []` (pgrep on the temp dir) or `close(force=True)` in finally; none found | pass |

Noise: round-to-round spread of the median is 2-5 ms; single prompts reach 60-110 ms now and then (max column), so a difference under about 3 ms is not measurable here. The harness is slow (a prompt round trip is about 50 ms with `goblin prompt` and `goblin record`), so only the redraw-vs-off difference means anything.

Not checked: T29b look by eye; the full suite; a bash newer than 3.2; NO_COLOR in bash; Python 3.9 running the whole pty suite (only the two calls asked for).

Bugs: none.
