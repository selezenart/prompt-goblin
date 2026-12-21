# Test report: T31a (round 20, `build/round-20`)

Verdict: **PASS** (no bugs found). Checked with the real `.venv/bin/goblin` in real zsh (pty, isolated HOME/ZDOTDIR/XDG_*/events file, `greet = true`, `redraw = true`) and a screen model with scrollback. The full suite was not run (another run was going on). New file: `tests/test_t31_acceptance.py` (16 tests, 16 passed, about 60 s; run alone with `.venv/bin/python -m pytest tests/test_t31_acceptance.py`). No production code or other tests touched. After the runs: no ticker or zsh child left.

| # | Item | Result | Evidence |
|---|---|---|---|
| 1 | Six moods move above the first prompt, own loop | pass | `test_each_mood_moves_above_the_first_prompt[ok,happy,love,sad,panic,sleepy]`: a goblin wrapper drops `--wake` so the stored mood shows; header says the mood, two redraws arrive per loop. Note: the screen model ignores colour, sad/sleepy steps differ in colour only, so redraw volume is counted, not shapes. A normal greeting is always `ok` (wake). |
| 2 | Long command typed while it moves (150 chars, wraps) | pass | `test_long_command_...`: line on screen intact before Enter, `${#x}` prints 150, ticker gone |
| 3 | After Enter one still goblin on screen and in scrollback | pass | same test, `seq 1 60` pushes it into scrollback: exactly one `mood` picture in scrollback+screen |
| 4 | Ctrl-C, empty Enter, resize | pass | `test_real_ctrl_c_empty_enter_and_resize_leave_no_ticker`: ticker gone, one picture, next command runs |
| 5 | Deadline (`idle_minutes = 0.05`) | pass | ad hoc: ticker gone after 2.8 s, one picture, no kids, next command fine |
| 6 | SIGHUP to the shell | pass | `test_sighup_to_the_shell_leaves_nothing`: ticker pid gone, shell exits |
| 7 | `ps`: no ticker or zsh child in any case | pass | tests check ticker pid and `pgrep -P`; final `ps` scan clean |
| 8 | Tab list, Ctrl-R while it moves | pass | ad hoc, real goblin, 3.5 s of frames: list and `i-search` stay, line intact, one picture |
| 9 | Two-line `PROMPT` + RPROMPT | pass | `test_real_two_line_prompt_...`: goblin above `top-line`, typed line keeps RPROMPT, one picture |
| 10 | Theme precmd rewriting PROMPT each prompt | pass | prompt stays `NEW> `, no goblin movement; ticker ends at its next step (up to 2.8 s, by design), not at once |
| 11 | `source` rc and `exec zsh` while it moves | pass | `test_real_source_and_exec_while_it_moves`: no second ticker, command runs |
| 12 | `greet = false` | pass | `test_greet_off_...`: no greeting, no child |
| 13 | `NO_COLOR` or 30 columns: still greeting | pass | `test_no_color_or_narrow_...`: `mood` text shown, no ticker, no frame |
| 14 | bash: greeting as before | pass | `test_bash_still_greets_once_...` (real bash pty): one greeting, no child |
| 15 | Python 3.9.6, `cli.main([... '--live' ...])` | pass | `test_python39_live_renders_when_available` (`-I`, PYTHONPATH=src, no bytecode): exit 0, output starts `pglive` |
| 16 | CPU over 20 s idle | pass | shell plus ticker: 0.01 s CPU in 20 s (0.0 %) |

## Observations (not bugs)
- Right after a command's output appears, the shell may still have a short child from the prompt hook; tests wait about 1 s before asserting "no children".
- A theme that rewrites PROMPT leaves the ticker alive until its next tick (<= 2.8 s), then it stops.

## Not checked
- macOS Terminal by eye (T31b), powerlevel10k, tmux, `prompt_subst` themes with `$(...)`.
- Full suite.
