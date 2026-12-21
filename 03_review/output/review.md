# Review: Round 20, T31a, fix round 1 (the greeting goblin moves until the first command, zsh)

Scope: `git diff 231e9da..a48afcc` on `build/round-20` (fix round 1, one commit), read together with the first round (`ede4e60..2f8f8e9`, reviewed before). Files: `hooks/zsh.sh`, `tests/test_t31_live.py`, `tests/test_t29_redraw.py`, `design-t31.md` §2.1 and `02_build/output/T31a.md`.

How I checked: I re-ran my first-round probes and new ones in a scratch copy of `a48afcc` (zsh 5.9 in a pty). The probes used the test harness's isolated HOME, ZDOTDIR, XDG_* and USELESS_FRIENDS_EVENTS. The real repo was not changed.

**Verdict: APPROVED (0 blocker, 0 should-fix, 2 nits).**

## Round 1 findings: status

1. **blocker, fixed** (last widget lost).
   - The handler is now a plain `zle -F $fd __goblin_ltick` handler (`zsh.sh:162`), so frame changes no longer touch `LASTWIDGET` or zle's "last command" state.
   - My probes now pass with a frame change between the keys: Up with `up-line-or-beginning-search` goes on to `echo alpha-one`, and `yank-pop` cycles to `one`.
   - Completion-skip: a `line-pre-redraw` hook (`__goblin_lpre`, `zsh.sh:110`) records `$LASTWIDGET`, and the handler skips frames after completion widgets.
     - Menu select: the listing stays.
     - After the menu choice is accepted and a key is typed, frames go on (probe).
     - Bracketed paste across 30 ms frames: intact.
   - New tests `test_up_line_or_beginning_search_survives_a_frame` and `test_yank_pop_survives_a_frame` cover it.
2. **should-fix, fixed** (frozen goblin after an in-place PROMPT edit).
   - `__goblin_lrestore` (`zsh.sh:111-121`) now also cuts our frame plus newline off the front of an edited PROMPT.
   - The handler then stops and redraws only if PROMPT changed (`zsh.sh:95-99`). A full replacement still has no frame at the front, so it is left alone (existing tests green).
   - My probe (`PROMPT=${PROMPT/PGMARK/QQMARK}`, then three commands): one picture, from before the edit, and no goblin above later prompts.
   - New test `test_edited_prompt_does_not_leave_a_frozen_goblin`.
3. **should-fix, fixed** (`test_t29_redraw.py:360-362`): the extra command now runs only for zsh, so bash checks the first command after the greeting again (green).
4. **Nits, fixed.**
   - The `%` test now calls `cli._live_output` itself.
   - C locale: `[[ -o multibyte && ${#…▄} == 1 ]]` falls back to the still greeting (new `c_locale` case, which checks that the stub only gets `status --brief --wake`).
   - design-t31 §2.1 header and the blink comment are corrected.

## Findings (new or still open)

1. **nit** `src/prompt_goblin/hooks/zsh.sh:162-164`: `__goblin_lpre` (line-pre-redraw) and `__goblin_lline` (line-finish) stay registered for the life of the shell after the goblin stops. The cost is one function call with one assignment on every redraw, which is negligible.
   - Side effect: from the first prompt on, `widgets[zle-line-pre-redraw]` is `azhw:…`. Seen in the probe: a user's own `zle -N zle-line-pre-redraw` widget is kept and still runs on every redraw.
   - A plugin loaded lazily *after* the first prompt that defines `zle-line-pre-redraw` with a plain `zle -N` replaces the dispatcher. Then only our skip rule is lost, and only while the goblin still moves.
   - Suggestion: in `__goblin_lstop`, deregister both with `add-zle-hook-widget -d line-pre-redraw __goblin_lpre` and `add-zle-hook-widget -d line-finish __goblin_lline`, so a stopped goblin leaves nothing behind.
2. **nit** `tests/test_t31_live.py:280`: the fast-typing loop went from 25 to 15 samples (0.3 s instead of 0.5 s). With `d="3 3"` that still spans several frames, so the check that the line stays intact while frames change still bites.
   - Runtime: `test_t31_live.py` plus the edited T29 test took 29.0 s here (37 tests) while the tester's full suite ran in parallel. That is at the 30 s limit in the acceptance criteria. Watch it on CI.

## What was checked (no finding)

- **Stop paths**, as in round 1: Enter, empty Enter, Ctrl-C, preexec (`source`, `exec zsh`, `exit`), zshexit, SIGHUP, deadline, resize, PROMPT replaced or edited, re-load while moving. All 37 tests are green.
- **No leftovers**: no child of the test shells left after my runs. The one `zsh -d -i` still alive belongs to the tester's full-suite run, not mine.
- **Plain handler**: it calls `zle reset-prompt` only after its checks, and only the handler and `lstop` write to the terminal, both through zle.
- **Coexistence**:
  - A user's direct `zle-line-pre-redraw` and `zle-line-init` widgets still run (probe).
  - A user's `zle -F` handler, their line-finish hook and `zshexit` still run (test).
  - The option sets and `set -u`/`set -e` from round 1 are unaffected: the new functions use `emulate -L zsh`.
- **Unchanged parts**: with `greet` off no hook is registered (`lstart` returns first). `bash.sh` and `goblin prompt`/`record` are untouched. No new Python.
- **Privacy**: no names, emails or absolute local paths in the diff.

APPROVED
