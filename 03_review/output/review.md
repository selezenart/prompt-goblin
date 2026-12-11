# Review: build round 10 (T23: re-load stacks faces) + plan/docs + commit-garden integration script

Verdict: **CHANGES NEEDED** (0 blockers, 3 should-fix, 3 nits)

Diff: round base is `2ef1dfe` (origin/main, merge of #8). Local `main` is stale at `78333be` (#7), so a literal `git diff main...HEAD` also shows all of round 9. I reviewed `git diff 2ef1dfe..HEAD` (commits 24a6ebc, 0fdfb54): `src/prompt_goblin/hooks/zsh.sh` (+3), `tests/test_r10_reload.py`, `_tools/integration_commit_garden.py`, `04_test/output/integration-commit-garden.md`, `01_architecture/output/tasks.md`, `00_brief/design-goblin.md`, `AGENTS.md`.

Tests: `tests/test_r10_reload.py` 4 passed; red proven (see below). Full suite not completed by me: it ran over 7 min without output and was auto-moved to background, so I stopped it (foreground-only brief). Tester (04) owns the full run.

## What I checked and found to be fine

- **Strip correctness (`zsh.sh:10`).** `RPROMPT=${RPROMPT/"$__goblin_prev"/}`: the pattern is double-quoted, so `*`, `?`, `[`, `(`, `%`, `\` and ESC in the segment match literally, whatever `GLOB_SUBST`/`KSH_ARRAYS`/`SH_WORD_SPLIT` the user has set (this line runs outside `emulate -L`). A real segment is `%{ESC[31m%}[1]%{ESC[0m%} %{ESC[34m%}(; _ ;)%{ESC[0m%}`, and it matches byte for byte. Only the first match is removed, and the same unanchored match is already used in `__goblin_apply` (`zsh.sh:55`). An anchored `#` would break rc files that do `RPROMPT="X $RPROMPT"`, so unanchored is the right choice. A user RPROMPT that already contains the exact segment, with its `%{..%}` colour codes, is not realistic. If the rc file re-sets RPROMPT before the eval, the stale segment is no longer there and the strip does nothing (correct).
- `RPS1` is the same parameter as `RPROMPT` in zsh, so it is covered. For `prompt_subst` users, the stored text is matched literally and nothing is expanded. `${__goblin_prev-}` is safe under `nounset`. `GOBLIN_PLACEMENT=none` followed by a re-load: the strip still removes the old face, and the face is then gone (desired).
- **Hooks are not registered twice.** `add-zsh-hook` already skips duplicates. I checked this with `zsh -f`: calling `add-zsh-hook precmd f` twice leaves `precmd_functions=(f)`. The strip runs before the `typeset -g ... __goblin_prev=` reset on line 13, which is the right order.
- **bash is immune.** The whole body is guarded by `-z ${__goblin_loaded:-}` (`bash.sh:8-9`), so a second `source` or a second `eval "$(goblin init bash)"` defines and resets nothing, and `__goblin_prev` keeps its value. On the second eval, bash-preexec is skipped because it is already imported, and the `__bp_adjust_histcontrol` no-op is simply defined again. Both bash cases pass.
- **The tests can fail.** I extracted HEAD into the scratchpad and deleted `zsh.sh:10`. `test_zsh_sourcing_hook_three_times_keeps_one_face` then fails with `segment stacked: '[G:ok] [G:ok] [G:ok] USERTXT'`. With the fix, `tests/test_r10_reload.py` gives 4 passed. `_check` asserts the exact prompt (`seg + " " + USER`), not only a count. `Session` points HOME, ZDOTDIR and XDG_* at tmp_path (`tests/shellpty.py:39-45,93`), and the eval tests use the real `goblin` under that HOME. The tests do no git writes.
- **Integration script.** Everything runs under `tempfile.mkdtemp` with a fake HOME, XDG_*, `GIT_CONFIG_GLOBAL`, `GIT_CONFIG_NOSYSTEM` and `GIT_CEILING_DIRECTORIES`. commit-garden is only imported, `sys.dont_write_bytecode` is set before the import, and `git status` in commit-garden is clean. Git commits go only to `$TMP/work/demo-repo`. The report replaces TMP with `$TMP`.

## Findings

1. **should-fix** `_tools/integration_commit_garden.py:14`: the default `COMMIT_GARDEN_DIR` is the owner's absolute home path (`/Users/<owner>/Documents/commit-garden`). This puts the owner's account name into a committed file of the (pushed) repo, and the script does not work on any other machine. Fix: no default. Require `COMMIT_GARDEN_DIR`, or default to a sibling folder `os.path.join(os.path.dirname(GOBLIN), "commit-garden")`, and exit with a clear message if `src/commit_garden` is missing.
2. **should-fix** `AGENTS.md:33`: says "Integration with commit-garden tested", but `04_test/output/integration-commit-garden.md:3` reports **FAIL (7/8)**: the §6 contract text has drifted between the two SOWs (Clock/Reading/Writing differ, Permissions/NFS caveat/Size are missing, the `command.name` wording differs). This failure is not tracked anywhere: T22 only lists "SOW §6 synced" as a dependency. Fix: say "tested: 7/8, contract-text drift open" in AGENTS.md, and add a small task (owner/architect) to sync SOW §6 into the commit-garden SOW, or record that the owner accepts the drift.
3. **should-fix** `02_build/output/`: there is no `T23.md` build note. Every other task has one (T01-T20), and 03_review/CONTEXT.md lists `02_build/output/T*.md` as an input. Fix: add T23.md with what changed, why bash needed no change, the red evidence and the test commands.
4. **nit** `01_architecture/output/tasks.md` (T23 "Cause"/"Fix", around lines 187-189): claims bash has the same bug (`bash.sh:11` resets `__goblin_prev`) and asks for "Same for the bash side". In fact `bash.sh:11` sits inside the `__goblin_loaded` guard and never runs again, so bash was never affected and `bash.sh` is untouched. The line refs `zsh.sh:52-53`/`zsh.sh:10` are also off by 3 after the fix (now 55-56 and 13). Fix: correct the cause text (zsh only; bash is guarded) and mark the bash tests as guards against regressions rather than red-first.
5. **nit** `_tools/integration_commit_garden.py:20-44,350`: TMP is removed only at the very end. An import error (lines 40-44) or a failing `git init` leaves `goblin-garden-it-*` behind in the system temp dir. Fix: wrap the run in `try/finally: shutil.rmtree(TMP, ignore_errors=True)`.
6. **nit** `_tools/integration_commit_garden.py:116`: `home if True else None` is dead code (use `home=home`). Line 207 `open(LOG).read()` leaves the file handle open (use `with`). Lines 294-295 busy-wait on the writer processes with no timeout (a hung writer hangs the script): add a deadline, or `p.wait(timeout=60)`.

## Not covered (no finding)

- A theme that rebuilds RPROMPT from scratch in its own precmd (p10k and similar) is already documented as `GOBLIN_PLACEMENT=none` territory. T23 does not change this.

## Re-review (fix round 1)

Verdict: **APPROVED** (0 blockers, 0 should-fix, 1 new nit)

Checked `git diff HEAD~1 HEAD` (753ca4b) and `git diff origin/main...HEAD`. Product code (`zsh.sh`, `tests/test_r10_reload.py`) is unchanged since round 10. The large line count on `_tools/integration_commit_garden.py` comes from re-indenting the body under `try:`. With `--ignore-all-space` the real change is 36+/12-.

Runs: `tests/test_r10_reload.py`: 4 passed. `_tools/integration_commit_garden.py`: checks 1-7 PASS, 8 FAIL (expected, T25), rc=1. No `goblin-garden-it-*` dir was left in the temp dir. `../commit-garden` stayed clean. `git grep artemselezen HEAD`: no hits. Side effect: the run regenerated `04_test/output/integration-commit-garden.md` with a new timestamp and new hashes, so that file is now modified in the working tree. I did not revert it.

| # | sev | status | evidence |
|---|---|---|---|
| 1 | should-fix | **fixed** | `_tools/integration_commit_garden.py:16-26`: the home path is gone. Lookup order is `--garden`, then `COMMIT_GARDEN_DIR`, then `<repo>/../commit-garden`. The script exits with a clear message if `src/commit_garden` is missing. |
| 2 | should-fix | **fixed** | `AGENTS.md:33` now says checks 1-7 pass and check 8 fails because of SOW lag (T25, owner). T25 was added in `tasks.md` and lists the missing items. |
| 3 | should-fix | **fixed** | `02_build/output/T23.md` was added: cause (zsh only), fix, red evidence, results. |
| 4 | nit | **fixed** | The T23 cause text in `tasks.md` now says zsh only, bash guarded by `bash.sh:8-9`, and gives the after-fix line refs `zsh.sh:55-56`/`:13`. "Same for the bash side" was removed. |
| 5 | nit | **fixed** | The whole run is inside `try: ... finally: shutil.rmtree(TMP)` (`:32`, `:377-378`). |
| 6 | nit | **fixed** | `home=home` (`:133`). `_read_text` and `with open` are used for file reads (`:107-109`, `:224`, `:329`). The writers have a 60 s deadline with `wait(timeout)` and are killed on timeout (`:311-318`). Writer stdout now goes to `DEVNULL`, which also avoids a pipe-full stall. |

### New finding

7. **nit** `_tools/integration_commit_garden.py:21-23` and docstring line 6: the script requires `<garden>/.venv/bin/python` to exist, but `GARDEN_PY` is never used anywhere else. commit-garden is imported in-process via `sys.path`. As a result, a checkout without a venv is rejected for no reason. Fix: drop the `GARDEN_PY` check and the "(must exist)" line, or actually use that interpreter.
