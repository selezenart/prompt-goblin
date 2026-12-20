# Review: Round 17, T27a (`goblin status --animate`)

Scope: `git diff 4fe561c..HEAD` on `build/round-17`, one commit (bf0e55a). Reference: `design-t27.md`, T27a in `tasks.md`.

**Verdict: CHANGES NEEDED (0 blocker, 2 should-fix, 5 nit).**

## Findings

1. **should-fix** `src/prompt_goblin/animate.py:95` (with `:70-74`): after Ctrl-Z, the final erase can delete the shell's own lines. The `resumed` flag is only handled when the loop goes on to draw. If it stops first, `last` still holds the old block, so the erase goes 8 rows up from the current cursor, over whatever the shell printed since.
   - Reproduced in real zsh and bash: Ctrl-Z, `echo KEEPME_2`, then one of: `bg`; narrow the window and `fg`; `fg` and Ctrl-C before the next frame (up to 0.2 s). Each time the output of the `echo` was gone. `bg` is the main case, it happens every time.
   - Breaks design section 3/4 ("not over the shell's lines").
   - Suggestion: `if last and not resumed:`. Tried in a scratch copy: the lines stay in all three cases. The current `bg` tests (`tests/test_status_animate.py:257`) only wait for text; add an assertion with the screen model that a line printed between Ctrl-Z and `bg` is still there.
2. **should-fix** `src/prompt_goblin/animate.py:97`: the cursor can stay hidden after a normal Ctrl-C. The terminal driver throws away output that is not read yet when Ctrl-C arrives. If the terminal has read the "hide" but not the end of that frame (slow ssh, busy terminal), the "show" is lost, and the erase does not send it again.
   - Reproduced on a pty: read 20, 100, 300 or 600 bytes of the first frame, send Ctrl-C: cursor hidden at the end, 4 of 4, exit code 0. With a terminal that keeps up it does not happen.
   - Suggestion: add `SHOW` to the erase write (`sprites.RESET + SHOW + UP + ...`). Tried: visible in 4 of 4. Update design section 4 ("nothing to restore") and add a test that reads only part of a frame.
3. **nit** `src/prompt_goblin/animate.py:88-91`: with `GOBLIN_DEBUG=1` the traceback is printed before the erase. The erase then goes up 8 rows from below the traceback, so it deletes the traceback and leaves part of the goblin (by reading). Suggestion: erase first, print after.
4. **nit** `src/prompt_goblin/animate.py:80-82`: Ctrl-C between the first frame's write and `last = block` leaves that goblin above the normal status (seen by raising the signal on lines 81 and 82). The window is microseconds and nothing is damaged; a line in design section 4 is enough.
5. **nit** `tests/test_animate.py:109`: the fake `sleep` has no tick limit. When `play` fails to stop, the test loops forever instead of failing: with the foreground check removed or `<= HEIGHT` changed to `<`, pytest was still running after 60 s. On CI that costs the 20-minute job limit. Suggestion: fail in `sleep` after about 100 ticks.
6. **nit** `src/prompt_goblin/sprites.py:152`: `put_beside` is used only by `beside`; `_block` has its own version. Suggestion: put its lines back into `beside` and keep only the `fit` split.
7. **nit** `02_build/output/T27a.md`: "Errors in the loop print a traceback ..., then erase" should follow whatever finding 3 changes.

## Checked

| Check | Result |
|---|---|
| Plain and piped `goblin status`, old against new code, 6 moods and snort | byte-identical; `--animate` in a pipe is the same too |
| Ctrl-C raised on each line of `play` | exit 0, no traceback, cursor visible. Same final screen except finding 4 and the lines before the loop starts |
| Ctrl-C before the first frame | before the loop: prints nothing, exit 0, like plain `goblin status`. During Python's own start-up: Python's traceback, exit 1, as for any `goblin` command |
| Ctrl-C twice, 1 to 100 ms apart | never a traceback. At 1 ms the status is not printed (exit 0); at 3-5 ms the second one can hit Python's shutdown and the process dies by SIGINT; from 10 ms on, normal status and exit 0 |
| SIGTERM, SIGHUP, SIGKILL between frames | dies by the signal, cursor visible (tests) |
| Closed output, closed terminal | exits, no message; the process ends |
| Errors in the loop | any exception ends it; cannot repeat or flood |
| Prompt path | `animate` imported only inside `_play_animation`; `test_hotpath.py` forbids it (read, not run) |
| State and event log | `load` only reads; the piped test compares the file tree |
| Python 3.9.6 | played and stopped with Ctrl-C: exit 0, normal status |
| Frames against design section 1; README | match |
| Privacy | diff and commit author/message: no names, emails or local paths |

Not checked: a real terminal by eye (T27b), tmux and screen, Linux.

## Tests

`test_animate.py`, `test_status_animate.py`, `test_sprites.py`: 92 passed in 9.4 s. `test_status_animate.py` with 24 busy processes: 5 of 5 runs passed, about 14 s each.

| Fault in a scratch copy | Caught |
|---|---|
| no new block after `fg` | 3 fail |
| no "hide" | 9 fail |
| no "show" | yes (run cut off at 60 s, waiting for "show") |
| no clear to end of line | 1 fails |
| erase only one line | 3 fail |
| unchanged block written again | 5 fail |
| Ctrl-C not caught | pytest itself is interrupted |
| no foreground check; 8 rows allowed | hang (finding 5) |
| findings 1 and 2 | not caught |

CHANGES NEEDED
