# Review: build round 5, fix round (`git diff cad1a04..HEAD`, commit af16deb)

Inputs: the previous round-5 review (14 findings), the fix notes (T09 "Fix round 2", T10 "Fix round 2", T16 "Fix round 1"), the coordinator's edits to `tests/test_r5_e2e.py` and `ci.yml`, and design §5.6, §6.1, §6.2.
I ran `GOBLIN_TEST_BASH=/bin/bash pytest tests/test_hook_bash.py tests/test_cli_init_bash.py tests/test_hook_zsh_idle.py tests/test_config.py`: 154 passed, 1 skipped. Afterwards no `/tmp/zsh-goblin-*` files were left. I did not re-run the full suite; the coordinator reports 469 passed, 1 skipped, 1 xfailed.

## Verdict: CHANGES NEEDED

Counts: blocker 0, should-fix 1, nit 3.

## Previous findings

| # | Status |
|---|---|
| 1 `.venv` hardcoded | Fixed. Three files now use `Path(sys.executable).parent / "goblin"`, with a module-level assert so a missing script fails collection instead of skipping. |
| 2 HISTCONTROL wiped | Fixed. The no-op `__bp_adjust_histcontrol` is defined in the wrapper; save/restore is removed; 3 tests added. |
| 3 erasedups | Fixed. The baseline is now the whole `history 1` line (number + text); test added. |
| 4 history-reloading PROMPT_COMMAND | Fixed. The baseline is taken in a wrapped `__bp_interactive_mode`, the last PROMPT_COMMAND item; test added (mutation-checked per the note). |
| 5 zsh `trap ALRM` clobbered | Fixed in function, but the fix brings in new finding N1 below. |
| 6 tests that can't fail | Fixed. Three separate no-TMOUT tests, break-and-restore checked per the note. |
| 7 REPLY | Fixed. Now uses `__goblin_r`; test added. |
| 8 OverflowError | Fixed. Range check before `isfinite`, plus try/except; tests added. |
| 9 idle rounding | Fixed. `math.ceil` in cli.py and `--idle-s=999999999` in the trap (design §5.6); real-CLI test added. |
| 10 CI 3.2 step | Fixed. `test_cli_init_bash.py` added, plus the `test_r5_e2e.py -k bash` step. |
| 11 weak trap test | Fixed. |
| 12 fork comment | Fixed. |
| 13 empty hook file | Fixed (`:`). |
| 14 empty Enter while asleep | Fixed (keeps the idle clock); test added. |

## Coordinator focus points
- **(a) zsh `__goblin_alrm_free`**: the umask is restored on every path and the file is removed on the success path. Nothing is printed, because errors go to `/dev/null` and the `trap` output goes into the file. No files are left behind (checked). The idea is sound: zsh 5.9 `$(trap)` really is empty (verified). The path is not safe, see N1. Cost: two extra forks per shell start (`$(umask)` and `command rm`), see N2.
- **(b) bash baseline**: correct.
  - The wrapper copies bash-preexec's own top-level/`force` check, then takes the baseline *before* `__goblin_bp_im force` sets interactive mode. The `history 1` subshell inside PROMPT_COMMAND therefore cannot trigger preexec.
  - Cost: one fork per prompt plus one per command, and only while ignorespace/ignoreboth/HISTIGNORE is set.
  - Survival: bash-preexec's reinstall (`__bp_install_prompt_command`) only rewrites PROMPT_COMMAND strings and calls the function by name, so the wrapper survives it. If something redefines `__bp_interactive_mode`, preexec still updates `__goblin_hb`, which is the older and weaker behaviour, not a failure.
- **(c) no-op `__bp_adjust_histcontrol`**: it is defined while `.bashrc` runs, after the vendored text. `__bp_install` runs later, from the install string in PROMPT_COMMAND at the first prompt. Both `__bp_hook_preexec_into_debug` (bash-preexec.sh:448) and `__bp_hook_preexec_into_ps0` (:467) call it by name at that time, so it is in effect on both paths. It also applies to a bash-preexec copy the user loaded earlier, which only adds privacy. One limit (not a finding): an `eval` typed into an already-running shell comes after the install, so it is too late.
- **(d) CI**: setup-python plus `pip install -e` puts the console script in the interpreter's `bin/`, which is `Path(sys.executable).parent`. The three files will run, not skip. See N3 for one test that still skips.

## New findings

N1. **should-fix (security, low exploitability)**: `src/prompt_goblin/hooks/zsh.sh:83-85`. The temp file is `${TMPPREFIX:-/tmp/zsh}-goblin-$$-$RANDOM`, which lives in shared `/tmp` and has a guessable name. zsh seeds `$RANDOM` from the pid and time at startup, so the name is predictable too. `noclobber` does not protect it: zsh's no-clobber open uses `O_EXCL`, but on `EEXIST` it falls back to opening an existing **non-regular** target. Repro (scratchpad):
```
mkfifo ff; ln -s $PWD/ff lnk
zsh -fc 'setopt noclobber; { print secret >lnk } 2>/dev/null'
```
This **blocks** until killed (an alarm ended it after 3 s, exit 142). A local user who plants symlinks to a FIFO at the predicted names hangs the victim's zsh at startup, and can read the user's trap listing. Fix: open the file with `zmodload zsh/system; sysopen -w -o excl,creat,nofollow -m 600 -u fd $tf`, which fails on any existing path and has no non-regular fallback. Then run `trap >&$fd`, read the file, `exec {fd}>&-`, and remove it. This also removes the umask juggling. Alternatively, write into the private (0700) state dir. Add a test with a pre-planted symlink to a FIFO that asserts the shell starts within the timeout and live sleep stays off.

N2. **nit**: `src/prompt_goblin/hooks/zsh.sh:82-85`: `$(umask)` and `command rm` cost two extra forks on every zsh start. Both go away with N1's `sysopen -m 600` (no umask change needed) and `zmodload zsh/files; zf_rm` (or the builtin `rm` from zsh/files).

N3. **nit**: `tests/test_hook_zsh_idle.py` (`test_sleepy_appears_for_fractional_idle_minutes`): this test still uses `skipif(not REAL.exists())`, while the three e2e files now fail when the script is missing. This is the only real-CLI test of finding 9's zsh side, so use the same module-level assert (or `pytest.fail`) to keep it from silently skipping.

N4. **nit**: `tests/test_cli_init_bash.py:11` (and the e2e files): `Path(sys.executable).parent` is right for venvs and CI. With `pip install --user`, though, the script goes to `sysconfig.get_path("scripts", f"{os.name}_user")`. Resolve it with `sysconfig.get_path("scripts")` first and fall back to `shutil.which("goblin")`, so local runs outside a venv give a clear failure instead of a confusing one.
