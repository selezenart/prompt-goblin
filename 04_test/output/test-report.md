# Test report: T27a `goblin status --animate` (round 17, branch build/round-17)

Verdict: **FAIL (one bug, low to medium: second Ctrl-C during teardown)**. Everything else in the acceptance list passes.

Method: the real `.venv/bin/goblin` in a pty (pexpect), the real 0.2 s tick, isolated HOME/XDG_*/USELESS_FRIENDS_EVENTS, output drained continuously (a tty drops unread output on Ctrl-C). A screen model replays the output. New file `tests/test_t27_acceptance.py` (11 tests, about 8 s, 4 runs green). The full suite was not run (the owner runs it). Existing tests and production code were not touched.

## Acceptance items

| Item | Result | Evidence |
|---|---|---|
| Real 0.2 s tick plays | pass | panic: 15 frame writes in 3 s; ok/happy/sad/sleepy/love 2-3 writes in 3 s |
| Ctrl-C: screen equals plain `goblin status`, all six moods, exit 0, cursor visible | pass | all six moods, real tick, replayed screen == plain screen, exit 0 |
| Live mood change | pass (existing test only) | `test_mood_change_shows_while_playing`; not re-run by hand |
| Ctrl-C at 20, 50, 100, 150, 200, 300, 450 ms (panic and ok) | pass | final == plain, exit 0, no traceback. Ctrl-C at 0 ms hits the interpreter start-up and kills it with SIGINT (same as any Python program, not a bug) |
| Two Ctrl-C quickly | **FAIL (intermittent)** | see bug 1; about 4 of 60 runs with a gap of 0-50 ms |
| SIGTERM, SIGHUP, SIGKILL | pass | 3 runs each: dies by the signal, cursor visible (last `?25h` after last `?25l`) |
| Ctrl-Z, `fg`, `bg`, `&` in zsh and bash | pass | real shells with the real goblin: Ctrl-Z returns to the prompt with the cursor visible; `fg` draws a new block (about 3 KB), Ctrl-C then rc 0; after `bg` and after `&` the job ends by itself ("done") |
| Narrow, under 9 rows, resize while playing | pass | resize to 8 rows, 5 rows, 20 cols, 40 cols: it stops by itself, exit 0, cursor visible; starting narrow or short is covered by existing tests |
| NO_COLOR, `color = false`, TERM=dumb, latin-1 | pass | each prints the plain status at once (byte-equal, exit 0, no frames). Baseline shows the sprite |
| `--animate | cat` equals plain piped output | pass | byte-equal, exit 0 |
| Nothing created or changed on disk | pass | tree, sizes and mtimes unchanged (new test and manual check). No `.pyc` written with PYTHONDONTWRITEBYTECODE=1 |
| CPU | pass | panic, 10 s: CPU time 0.15 s to 0.16 s (0.01 s), RSS about 12-19 MB |
| Python 3.9.6 (system, no pytest) | pass | `PYTHONPATH=src`, stdlib `pty`, `prompt_goblin.cli.main(['status','--animate'])`, mood happy: frame drawn, Ctrl-C, exit 0, mood line printed, cursor visible, no traceback. Nothing installed |
| Half blocks outside the face | not checked here | covered by existing `test_animate.py`; no new evidence |
| New tests under 15 s, no process left | pass | new file 8 s; `pgrep` shows no goblin left from this run |

## Bugs

### 1. A second Ctrl-C during teardown leaves a half-finished screen or kills the command (intermittent)
Cause, from the code: `cli.main` catches `BaseException` (cli.py around line 791-798) and exits 0 quietly. A KeyboardInterrupt that arrives while `play` writes the erase, or while the normal status prints, is therefore swallowed; in another run Python died by SIGINT.
Observed (continuous reader, real tick, `goblin status --animate`, panic mood):
- exit 0, but the screen still shows the last animation frame and the status is missing (output ends with `?25h^C^C`);
- in another run: killed by signal 2 while printing the paths (status cut off after `state.json`).
Steps: `.venv/bin/python` with pexpect, spawn `goblin status --animate`, wait 0.08-0.3 s, send `\x03`, then `\x03` again 0-10 ms later; repeat 20 times. About 4 of 60 runs failed. The old timing probe was in the scratchpad (not committed).
Suggested fix (for the implementer, not applied): ignore SIGINT after the first one while erasing and printing the final status, or finish the erase and the plain status in a `try/finally`.
Not added as a test because it is intermittent.

**Update after the fix:** a second Ctrl-C is now ignored; 60 runs (gaps 0-50 ms): exit 0, status always complete. Covered by `test_a_second_ctrl_c_does_not_cut_off_the_status`.

## New test file
`tests/test_t27_acceptance.py`: real tick plus final screen, early Ctrl-C (50, 150, 300 ms), three signals, three no-sprite cases (NO_COLOR, TERM=dumb, latin-1) ending by themselves, nothing changed on disk.

## Not checked
tmux and GNU screen; a real terminal emulator (T27b); mid-frame kill window (design section 4 limit).
