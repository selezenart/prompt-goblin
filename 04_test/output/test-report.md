# Test report: T32a (branch `build/round-21`)

Verdict: **PASS** (no bug found). Scope: the real `goblin` in real zsh/bash in a pty, isolated HOME/ZDOTDIR/XDG_*/events file,
`greet = true`, `redraw = true`, VT screen model with scrollback. The full suite was not run (another run was going on).
New file: `tests/test_t32_acceptance.py`, 3 tests, 3 passed in 3 runs (about 25 s together), every shell closed and reaped.
No production code or other tests touched.

## Items

| Item | Result | Evidence |
|---|---|---|
| Long session, 25+ commands: output of 1, 30, 200 lines; `false`; `ls` failure; `goblin pet`; `goblin sleep`; git commit in a temp repo; multi-line `for`; `cat` reading stdin; `less` on a 500-line file and `q`; `sleep 5` + Ctrl-C; Ctrl-C at the prompt; 3 empty Enters; Ctrl-L | pass | at every prompt the screen had one goblin, 8 rows, directly above the cursor row; test `test_real_long_session_...` |
| Mood right | pass | sad after `false` and after the `ls` failure, love after `goblin pet`, sleepy after `goblin sleep`; Ctrl-C of `sleep 5` leaves the mood unchanged (130 is a signal exit by design, `mood.py`) |
| None above finished lines, none in scrollback | pass | 200+ lines scrolled; no `mood`, `counters` or half-block text in the recorded scrollback; whole history holds exactly 1 goblin |
| No small face on finished lines (goblin showing) | pass | regexp for a face at line end over scrollback + screen: no hit |
| Typing and Up recall exact | pass | 42-char line typed 10 ms apart came back exact; Up gives `false`; Up Up gives the right older command |
| Ctrl-L | pass | goblin at rows 0-7 (mood row 3), prompt below |
| Resize narrow then wide | pass | 120 -> 40 cols: goblin dropped, small face back, ticker gone; next prompt at 40: no goblin; back to 120: one goblin, one ticker, one goblin in the whole history |
| NO_COLOR, short window (12 rows), narrow | pass | small face only, no ticker (manual runs; existing `test_real_goblin_falls_back_...` covers them too) |
| `redraw = false` | pass | `false` and `goblin pet` print as before: small face on RPROMPT, `[1]` badge, `goblin pet` output with the face, no goblin picture, no ticker |
| bash unchanged | pass | real bash with the real goblin: printed picture on greeting, on `false` (sad) and on `goblin pet` (love): 3 pictures, small face before the prompt, no child process; test `test_real_bash_keeps_...` |
| Latency Enter -> new prompt (`:` command, median of 20, 4 alternating runs, a suite was running) | pass (noise) | redraw on 210 / 169 ms, off 232 / 155 ms (min 123-157, max 263-877). Difference is below the noise, no extra cost visible |
| No zsh child or ticker left after exit | pass | `Term.__exit__` asserts no children; `ps` after the sessions showed nothing from the test dirs |
| macOS Terminal look, real reflow, other terminals | not checked | the model does not reflow (owner, T32b) |

## Observations (not bugs; for the T32b look)

1. After a resize the goblin is dropped only at the next frame, so up to about 3 s (ok mood blink step) it stays frozen above the prompt
   (still picture, no small face); the transient on Enter clears it. Measured 3.0 s at 120 -> 40 columns.
2. With the goblin off (narrow, short, NO_COLOR, redraw off) the small face stays on finished lines, as before T32 (design: "as today").
3. `pgrep -P` can briefly show a second child right after Enter; the new test waits for exactly one ticker instead of asserting it at once.

## Failures

None. Reproduce the new tests: `.venv/bin/python -m pytest tests/test_t32_acceptance.py -q`
