# Review: Round 17, T27a (`goblin status --animate`), third review

Scope: the fixes for the last two findings, uncommitted on top of eb8f65b (`tests/test_t27_acceptance.py`, `design-t27.md`). Product code is unchanged since eb8f65b, so the results of the second review below still hold.

**Verdict: APPROVED (0 blocker, 0 should-fix, 1 nit).**

## Findings

1. **nit** `tests/test_t27_acceptance.py:98` (`test_ctrl_c_soon_after_the_first_frame[0]`): with delay 0 the Ctrl-C comes right after the first frame. Design section 4 lists that moment as a limit where an old frame may stay, and the test would then fail. It did not happen in 250 runs without extra load, so this is only a possible rare flake. Suggestion if it ever fails: use `wait=2` for that case.

## Findings of the second review

| Finding | State |
|---|---|
| Flaky `test_early_ctrl_c[0.05]`, fixed waits in the signal and real-tick tests | fixed: the tests wait for whole frames, so a slow Python start no longer matters. The checks are as strict as before. Ctrl-C before the first frame is no longer tested; that is acceptable, its result depends on Python's start-up |
| Design did not name the lost shell lines after a half-read frame | fixed: one sentence in section 4 |

`test_t27_acceptance.py`: 11 passed in 6.6 s.

## Findings of the first review

| Finding | State |
|---|---|
| 1. Erase after Ctrl-Z deletes the shell's lines | fixed: `bg`, `fg` in a narrow window, and `fg` with a quick Ctrl-C keep them in zsh and bash |
| 2. Cursor stays hidden after Ctrl-C in a half-read frame | fixed: visible in 4 of 4 (20, 100, 300, 600 bytes read) |
| 3. Debug traceback erased | fixed, with a test |
| 4. First-frame window | documented in design section 4 |
| 5. Tests loop forever instead of failing | fixed: the "8 rows allowed" fault now fails |
| 6. `put_beside` | folded back into `beside` |
| 7. T27a note | updated |
| Tester: second Ctrl-C cuts off the status | fixed, see below |

## Second review: the Ctrl-C handler (`cli.py:355-360`)

| Check | Result |
|---|---|
| Three SIGINT in a row, 40 runs each on Python 3.14 and 3.9.6 | always exit 0, full status, no error text |
| Two Ctrl-C 1 to 100 ms apart, 36 runs | always exit 0, no traceback; an old frame stayed above the status in 2 (design section 4) |
| Scope | installed only for `--animate` on a terminal; the process ends right after the status, so nothing else sees it. Plain `goblin status` and the prompt are unchanged |
| Animation does not start (`color = false`, too small) | by reading: the first Ctrl-C ends the command with exit 0, as before |
| Output blocked (terminal not reading, or Ctrl-S), then Ctrl-C twice | ends with exit 0 at once: Ctrl-C empties the queue and resumes output. If the status itself ever blocked, Ctrl-\ or SIGTERM still work |

## Second review: new tests

| Fault in a scratch copy | Caught |
|---|---|
| erase also after Ctrl-Z | 3 fail (one pure, zsh, bash) |
| no "show" in the erase | 2 fail |
| second Ctrl-C not ignored | 1 fails |
| 8 rows allowed | 2 fail, no hang |

- The `bg` test waits for text and compares with the screen model; it found the fault in both shells. Nothing in it is macOS-only.
- The half-read-frame test should not be flaky on Linux (by reading). Linux may keep more of the unread output, so there it may pass without the fix; macOS catches it.
- `test_animate.py`, `test_status_animate.py`, `test_sprites.py`: 98 passed in 11 s. `test_status_animate.py` with 24 busy processes: 2 of 2 runs passed.

Privacy: diff and commit author/message have no names, emails or local paths.

Not checked: Linux, a real terminal by eye (T27b), tmux and screen, the full suite.

APPROVED
