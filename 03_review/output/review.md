# Review: build round 8, fix round 1 (T19)

Diff: `git diff 5cd8fcb..HEAD` (commit 797304b). Notes: 02_build/output/T19.md "Fix round 1". The earlier round 8 review (base `main...5cd8fcb`) found 1 medium, 1 low and 6 nits. This review re-checks them and reviews the new hook export and the new tests.

I ran `.venv/bin/python -m pytest tests/test_status_doctor.py tests/test_record.py tests/test_r8_e2e.py tests/test_hook_zsh.py tests/test_hook_zsh_idle.py tests/test_hook_bash.py tests/test_hotpath.py tests/test_cli_prompt.py -q`. Result: 184 passed, 1 skipped. The real `~/.local/state/prompt-goblin`, `~/.config/prompt-goblin` and `~/.local/share/useless-friends` still do not exist afterwards, and `git status` is clean.

## Verdict: APPROVED

0 blockers, 0 medium, 1 low (should-fix, does not block), 2 nits.

## Earlier findings: status

| # | Earlier finding | Status |
|---|---|---|
| 1 (medium) | tmout check blind to unexported TMOUT | **Fixed.** zsh.sh exports `GOBLIN_LIVE_SLEEP=on\|off:<reason>` and bash.sh exports `off:bash`. `_chk_tmout` (`cli.py:407-425`) reads that variable. Each zsh reason gets a fitting message. bash gets an `ok` info line ("a TMOUT in bash is its own auto-logout") with no zsh advice. A missing variable gives `warn hook not loaded`. Real pty tests cover zsh with a user TMOUT, zsh with none, bash with TMOUT, and no hook. The note says they went red with the export removed. |
| 2 (low) | pet/feed/sleep ignore `events = false` | **Fixed.** `cli.py:201` uses `_refreshed_config(state)`, and a parametrized test covers pet, feed and sleep. |
| 3 (nit) | raw `ts` printed by status | **Fixed.** `_clean()` replaces control and escape characters in ts, event and data. There is a test with ESC/BEL. |
| 4 (nit) | hook hint always says zsh | **Fixed.** The hint now names zsh or bash from `$SHELL`. |
| 5 (nit) | a failed check lost its name | **Fixed.** Checks are now (name, callable) pairs. |
| 6 (nit) | hard-coded p50 indices | **Fixed.** p50 uses `statistics.median`. |
| 7 (nit) | "0 of 2 present … 0600" | **Fixed.** It now says "none yet (made on first prompt)". |
| 8 (nit) | sourceless full cache treated as current | **Skipped with a reason** (outside T19's files, harmless today). Accepted. |

## Hook edits

- **bash.sh:** the only change is the export line, which gains `GOBLIN_LIVE_SLEEP=off:bash`.
- **zsh.sh:** more than the export line changed. `__goblin_alrm_free` now records a reason in `__goblin_why`, and the enable condition became an if/elif chain. I traced it: live sleep is enabled in exactly the same cases as before. The order (idle, TMOUT, TRAPALRM, alrm_free) and the short-circuiting are the same, and the success path leaves `__goblin_why` empty. Every failure path sets a reason, with a `:=state-dir` fallback.
- **Unchanged in zsh.sh:** `emulate -L zsh` is still the first line of `__goblin_alrm_free` and TRAPALRM, nothing new prints, and nothing touches precmd/preexec, `$?` handling or Q1b. All of the new code runs once at init, not on the prompt path.
- **No leaks:** the variable's values are fixed tokens (`on`, `off:` + one of 7 constant words). It carries no paths and no user data. Doctor truncates an unknown reason to 20 characters.
- **`exec zsh` and subshells:** `exec zsh` re-runs .zshrc and re-exports a fresh value. Subshells `( … )` inherit the same, correct value. A nested shell without the hook inherits stale values, the same known limit as `GOBLIN_HOOK`/`GOBLIN_HOOK_SHELL`.

## Open findings

1. **should-fix (low)**: `src/prompt_goblin/hooks/zsh.sh` (the new if/elif before the export) gives the wrong status when the hook text is evaluated a second time in the same shell, for example `source ~/.zshrc` (zsh.sh has no load guard). The first eval set `typeset -g TMOUT=$__GOBLIN_IDLE_S` and our TRAPALRM. On the second eval, `(( ${+TMOUT} ))` is true, so the hook exports `GOBLIN_LIVE_SLEEP=off:user-tmout`. `doctor` then warns "your own TMOUT is set in zsh … remove it", but the TMOUT is ours and live sleep is still working. Behaviour is unchanged; only the diagnosis is wrong. Fix: before the elif chain, treat "already ours" as on, for example `if [[ ${functions[TRAPALRM]-} == *__goblin_asleep* && ${TMOUT-} == $__GOBLIN_IDLE_S ]]; then __goblin_why=` (skip the re-define). Alternatively, leave `GOBLIN_LIVE_SLEEP` untouched when it is already `on` and TRAPALRM is ours. Add a pty test that evals the hook twice.

2. **nit**: `tests/test_status_doctor.py:165`. `_NEED = {...}` is never used, and the new imports `pexpect` and `time` are unused in this file. Fix: remove them.

3. **nit**: `src/prompt_goblin/hooks/zsh.sh` (`__goblin_alrm_free`). When `$(<$tf)` fails to read the probe file, rc stays 1 and the reason becomes `user-alrm-trap`, which tells the user they have an ALRM trap they may not have. This is rare. Fix: set `state-dir` (or a new `probe`) when the read fails, and `user-alrm-trap` only when the listing really contains ALRM.
