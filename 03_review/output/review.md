# Review: build round 5 (T09, T10, T11, T16 + fix rounds)

Branch `build/round-5` vs `main` (`git diff main...build/round-5`, commits 04fc164, cad1a04).
Inputs: design.md §5.3, §6.1, §6.2, §7, §10, §15 (Q1b, Q3); SOW rev. 2.2; notes T09/T10/T11/T16.
`hooks/bash-preexec.sh` body was not reviewed. Its header is correct: the file minus its 5-line header hashes to the stated sha256 `33de4e70…2752`, and LICENSE carries the MIT notice.

Suite (`--ignore=tests/test_r5_e2e.py`): 380 passed, 1 skipped, 1 xfailed. `tests/test_r5_e2e.py` is untracked and not in this diff (probably the parallel tester's file). With it included, 11 tests fail there. I did not review that file.

## Verdict: CHANGES NEEDED

Counts: blocker 1, should-fix 8, nit 5.

I reproduced every bash/zsh finding below with a throwaway pty test or a one-liner. The probes are in the scratchpad only. Nothing in the repo was changed.

## Findings (most severe first)

1. **blocker**: `tests/test_cli_init_bash.py:11`: `GOBLIN = ROOT / ".venv" / "bin" / "goblin"` is hardcoded, and nothing skips the tests when the path is missing. CI installs with `pip install -e` into the setup-python interpreter, so there is no `.venv`. `test_emitted_script_is_valid_bash` then fails with FileNotFoundError. The other two tests put a PATH without `goblin` on it, so the hook never loads and `hook=1` fails. All 4 CI jobs go red. Fix: use `Path(sys.executable).parent / "goblin"` (or `shutil.which("goblin")`). Do not quietly skip in CI; this is the only test of the init wrapper.

2. **should-fix (privacy)**: `src/prompt_goblin/hooks/bash.sh:17` + `:85`. HISTCONTROL is captured when the hook is sourced, then forced back at the first prompt. A value the user sets later in `.bashrc` is lost. Repro: `rc_extra="HISTCONTROL=ignoreboth"` (after the hook) leaves `HISTCONTROL` **unset** after the first prompt. Leading-space commands, which people use for secrets, then go into `~/.bash_history`. The README now promises "the goblin puts your own value back". Fix options:
   - Stop bash-preexec from changing HISTCONTROL at all: in the cli.py wrapper, after the vendored block, define `__bp_adjust_histcontrol() { :; }`. The vendored file stays unmodified. The stale-history guard already covers the side effect.
   - Or, at the first precmd, restore only when the current value equals bash-preexec's transform of the captured value.

   Add a regression test with HISTCONTROL set after the eval.

3. **should-fix**: `src/prompt_goblin/hooks/bash.sh:65`: the stale-history guard compares only the history *number*. With `HISTCONTROL=ignoreboth:erasedups` (or `ignorespace:erasedups`), a common setting, re-running any command already in history erases the old entry, so the number stays the same. The command is then treated as a leading-space command and gets empty w1/w2. Repro: `true`, `git commit -m one`, `make`, `git commit -m one` → last record is `--w1= --w2=`, so the love trigger is lost. This goes well beyond the README limit ("same command twice in a row"). Fix: keep the whole `history 1` line (number + text) as the baseline and treat it as stale only when both match. Then only exact consecutive repeats stay ambiguous, which is already documented. Add an erasedups test.

4. **should-fix**: `src/prompt_goblin/hooks/bash.sh:65` + `:86`: the baseline `__goblin_hn` is only updated in preexec and at the first precmd. A user PROMPT_COMMAND that loads history, such as the common shared-history `history -a; history -n` or `history -c; history -r`, runs *after* our precmd and moves the number. The next leading-space command then gets the newest loaded entry's words. Repro: `PROMPT_COMMAND='history -r other'`, where `other` contains `git push`; then ` echo secret` is recorded as `--w1=git --w2=push`. That is wrong words and a false "love" trigger; the typed secret itself does not leak. Fix: in DEBUG-trap mode (bash < 5.3), cross-check the first word against `$BASH_COMMAND` and blank the words on mismatch. Otherwise, at least add it to README Known gaps with a test pinning the behaviour.

5. **should-fix**: `src/prompt_goblin/hooks/zsh.sh:76`: the T10 note says "a user `trap ... ALRM` defines TRAPALRM in zsh", and that is false. In zsh 5.9, `zsh -fc 'trap "print hi" ALRM; print ${+functions[TRAPALRM]}'` prints `0`. A user `trap '…' ALRM` without TMOUT is silently replaced by our TRAPALRM (verified: `kill -ALRM $$` runs ours). This breaks the T10 acceptance rule (user TRAPALRM/`trap ALRM` untouched). Design §6.1's `$(trap -p ALRM)` would not work either, because zsh's `trap -p ALRM` prints nothing. Fix: at init time, also check the output of plain `trap`, e.g. `[[ $'\n'"$(trap)" != *" ALRM"* ]]`. Init time is not the hot path.

6. **should-fix (tests that can't fail)**: `tests/test_hook_zsh_idle.py:97-111`. `test_user_trapalrm_before_hook_still_fires` and `test_user_trap_alrm_builtin_is_respected` both also set `TMOUT=1`, so the `${+TMOUT}` check alone skips our block. They pass even if the TRAPALRM/`trap` detection is deleted, which is how finding 5 went unnoticed. Fix: add variants without TMOUT that assert the user's handler is still registered and still runs on `kill -ALRM $$`.

7. **should-fix**: `src/prompt_goblin/hooks/bash.sh:19-27` (callers at 61, 74, 86, 93): `__goblin_histnum` and `__goblin_now_ms` write the global `REPLY` in preexec and precmd. That clobbers the user's `read` result. Repro: `REPLY=userval`, then `echo "$REPLY"` prints `0`. The same happens after a plain `read`. Fix: use a private variable (`__goblin_r`) or `local REPLY` in the callers. The design sketch has the same flaw.

8. **should-fix**: `src/prompt_goblin/config.py:112` (also reached via `:155`): `math.isfinite(val)` raises `OverflowError` for a huge int. Repro: a cache with `"idle_minutes": 10**400` and a matching `source` makes `refresh_cache()` raise `OverflowError: int too large to convert to float`. That breaks the "never raises" contract, and T19 will call it from `record`/`init`. In config.toml the same value makes `load_config` drop *all* keys to defaults instead of only this key. Fix: in `_valid`, check `0 < val <= 1440` first and call `isfinite` only for floats, or treat any exception as invalid.

9. **should-fix**: `src/prompt_goblin/cli.py:80` with `src/prompt_goblin/hooks/zsh.sh:83`: TRAPALRM passes `--idle-s=$__GOBLIN_IDLE_S`, which is `round(minutes*60)`. The engine compares it against the float `cfg.idle_s = minutes*60`. When rounding goes down, sleepy never shows: `idle_minutes = 0.104` → baked 6, engine 6.24 → `step` returns the previous mood, sets `__goblin_asleep`, and no sleepy appears for that idle period. The same happens when idle_minutes is raised in config.toml after `init` (the cache changes, the baked value does not). Fix: pass a large value as design §5.6 says (`--idle-s=<large>`, e.g. 999999999), and/or use `math.ceil` in `_idle_seconds`.

10. **nit**: `.github/workflows/ci.yml:49`: the macOS `/bin/bash` 3.2 step does not run `tests/test_cli_init_bash.py`. The function wrapper around bash-preexec is therefore never tested on 3.2 in CI, because `bash` on the macOS runner's PATH is Homebrew 5.x. Add the file to that step after fixing finding 1.

11. **nit**: `tests/test_hook_zsh_idle.py:114-119`: `test_trap_never_prints_and_returns_zero` calls TRAPALRM manually *after* the trap already fired, so only the idempotent early-return path runs. It also asserts nothing about output. Fix: reset `__goblin_asleep=` before the call and assert no output between the command echo and `RC=0`.

12. **nit**: `src/prompt_goblin/hooks/bash.sh:21`: `$(builtin history 1)` forks a subshell in every preexec. The file header says "no subprocess". Say so in the comment; finding 3's fix can reuse the same single read.

13. **nit**: `src/prompt_goblin/cli.py:93-110`: if a hook file is missing (broken install), `_read` returns `""`. `goblin init bash` then emits `if …; then\nfi`, a bash syntax error printed at every shell start. Put a `:` inside the `if` body.

14. **nit**: `src/prompt_goblin/hooks/zsh.sh:61`: an empty Enter while the live sleepy face is shown resets `__goblin_last` but not `__goblin_asleep`. The next real command then shows no snort although the goblin was visibly asleep (design §5.3/AC5 intent). Decide and document, or keep the idle clock while `__goblin_asleep` is set.

## Checked and fine
- bash.sh: no `${v,,}`, `declare -A`, `mapfile` or negative indexes. `$?` is captured as the first statement and returned. Nothing touches PROMPT_COMMAND. The PS1 prefix is removed by its quoted literal value, so it is never duplicated (tested on 3.2). Nothing is printed. The record runs in a `( … & )` subshell. Q1b uses `type -t --`, with exit 127 as a backstop. preexec ends with an assignment (rc 0), so `extdebug` users are never blocked.
- `goblin init bash` wrapper: bash-preexec's top-level `return`s only leave `__goblin_init`. It has no top-level `local`/`declare` that would become function-local. A user-loaded bash-preexec wins. `unset -f` removes the wrapper. Config values reach the shell only as `%d`.
- zsh live sleep: installed only with a positive-integer idle value and no user TMOUT/TRAPALRM function. Returns 0 on every path, prints nothing, and persists nothing, so there is no clash with Q3.
- cli.py: `record` uses a separate silent parser (no stdout/stderr, no state file). pet/feed/sleep work as specified. `prompt` still imports no argparse or config (test_hotpath FORBIDDEN list).
- config.py: tomllib is used when importable, otherwise the fallback; both are tested. The clamp is applied in `validate`. Python 3.9 syntax, stdlib only.
- Tests are isolated from the real home (conftest XDG + `_repo_untouched`). Zsh idle timing uses polling with generous limits.
