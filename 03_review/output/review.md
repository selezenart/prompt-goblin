# Review: build round 9 (T20 and carry-over nits)

Diff: `git diff main...HEAD` (branch build/round-9, commit c7864b7). Task: tasks.md T20. Reference: design.md §4 and §6.1, the README "Known gaps" section.

I ran `.venv/bin/python -m pytest -q tests/test_r9_core.py tests/test_r9_zsh.py tests/test_acceptance_misc.py`: 11 passed. Afterwards `~/.local/state/prompt-goblin` and `~/.config/prompt-goblin` still did not exist, `git status` was clean and HEAD had not moved. I also ran the zsh re-load cases by hand (`zsh -f -i` with a stub goblin, in the scratchpad).

## Verdict: CHANGES NEEDED

0 blockers, 2 should-fix, 3 nits.

## Findings

1. **should-fix** `src/prompt_goblin/hooks/zsh.sh:121-125`: on a re-load, our `TRAPALRM` stays in place after the user takes over `TMOUT`, and it then swallows their auto-logout. How to reproduce: load the hook (live sleep `on`, TMOUT=300), set `TMOUT=600` (for example in `.zshrc` before the `eval`), then `source ~/.zshrc`. The result is `TMOUT=600`, `GOBLIN_LIVE_SLEEP=off:user-tmout` and `${+functions[TRAPALRM]}=1`, and the function is still ours. When the user's 600 s timeout runs out, zsh calls our trap and does not log out. This matters on shared 42 machines. Line 125 then clears the marker, so a later re-load never cleans this up. The README gap at line 136 covers only a TMOUT set *after* the eval, and "put the eval last" does not help in this case. This was already true before round 9, but it is the re-load path this round changed. **Fix:** decide about our `TRAPALRM` separately from TMOUT. If the marker is set and `${functions[TRAPALRM]}` contains `__goblin_asleep`, always `unfunction` it. Drop TMOUT only when it still equals the marker. Add a test in `tests/test_r9_zsh.py`: a different TMOUT between loads leaves no `TRAPALRM`.
   - The same root cause, after `unset TMOUT` between loads, gives `C: TMOUT unset, off:user-trapalrm, TRAPALRM=1`. Here our own leftover trap turns live sleep off and is reported as a *user* TRAPALRM. The fix above solves this too.
   - On the question asked: TMOUT is dropped only when the marker is set (only after we installed it) and `$TMOUT` equals it exactly. So a user TMOUT is never dropped beyond the documented equal-value limit. The new case, a user `trap … ALRM` while TMOUT is still ours, drops a TMOUT the user never set, which is correct.

2. **should-fix** `02_build/output/T20.md` (missing): this round has no implementer note. The 03 inputs require `../02_build/output/T*.md` for the round. The claims in the commit message and the docstring ("Failure was shown by putting the word on goblin's argv", red runs for the r9 tests, the AC8 deviation) cannot be checked against a note. **Fix:** add T20.md with what changed for each carry-over item, the red evidence for each new test, and the reason for the AC8 deviation.

3. **nit** `tests/test_acceptance_misc.py:33-35,42-45` (and the docstring at line 14): the new file brings back the old `sys.executable` lookup and copies the bash-param logic, when it should use `goblin_bin.GOBLIN` / `goblin_bin.bash_bins()` like every other file changed this round. As a result, a `pip install --user` setup fails here with "goblin console script missing", which is the very carry-over item this round fixes elsewhere. The no-skip rule is kept, because it fails with an assertion. **Fix:** `from goblin_bin import GOBLIN, bash_bins` and build `_SHELLS` the same way as `test_acceptance_hooks.py:40-43`.

4. **nit** `README.md:137`: the new zsh.sh lines 121-123 also drop an equal-value user TMOUT when a user `trap … ALRM` replaced our `TRAPALRM`. In that case doctor says `off:user-alrm-trap`, not `on`, and the user's auto-logout trap loses its TMOUT. **Fix:** reword it, for example "…the goblin cannot tell it from its own and drops or takes it over".

5. **nit** `tests/test_acceptance_misc.py:6`: the docstring line is about 200 characters long. Wrap it like the rest of the file.

## Checks asked for

- **zf_mkdir / zf_rm fallbacks (zsh.sh:89, 95, 113):** `zmodload -F … 2>/dev/null` loads only the `zf_`-prefixed builtins, so the user's `mkdir`/`rm` are not shadowed. `$+builtins[...]` picks `command mkdir/rm` when the module is missing. Both run at init only, inside `__goblin_alrm_free` under `emulate -L zsh`. `test_probe_cleanup_forks_no_rm` can fail, because the fake `rm` is first on PATH. The fallback branch has no test, which is acceptable.
- **0700 parent creation (zsh.sh:90-97):** only missing parts are created. The walk stops at anything that exists or is a symlink, including a dangling one. Existing folders are never chmod'ed (mkdir on an existing folder fails silently), and `zf_mkdir -m` / `mkdir -m` ignore the umask. A symlinked parent is followed, which is fine for NFS homes. The state dir itself must still pass `(N/f:0700:U)`, which does not follow a symlink, so a planted symlink or a wrong mode still gives `off:state-dir`. Races go only against the user's own folders, and the final check catches them. Python's `ensure_private_dir` (state.py:79-94) does the same thing. The test (umask 022, existing 0755 parent) checks both the created folders and the folder it must not touch.
- **save_state bool and event gating (state.py:150-156, cli.py:68-69, 200-201):** returns True/False and never raises. No other caller uses the return value. The mood event is now written only after a state write that succeeded, which matches design §4 ("persisted mood"). `test_r9_core.py` blocks the state folder with a plain file, so the write fails even as root. The event log is elsewhere, so the negative tests can fail. Each has a positive control.
- **Hot path unchanged:** preexec, precmd, `__goblin_apply` and the TRAPALRM body are untouched. All changes are in init code.
- **Tests stay isolated:** conftest sets `XDG_*`/`USELESS_FRIENDS_EVENTS` for every test and checks repo HEAD. The pty tests set HOME/ZDOTDIR/XDG/GIT_CEILING_DIRECTORIES. I confirmed after the run that nothing was written to the real home and HEAD did not move. The r3 decay test now checks the exact sequence `sad, sad, ok`, and the dead helpers and the ps test that could not fail are gone.
- **goblin_bin.py:** an assertion at import, never a skip. It also searches the `*_user` scheme scripts dir, and `bash_bins()` honours `GOBLIN_TEST_BASH`, so the `/bin/bash` params are no longer duplicated.
- **AC8 deviation (`sh -c 'sleep 3; :' s3cr3t-arg`):** this still meets the intent of SOW AC8. The secret is still the third word of a command running at the same time (w1=`sh`, and w2 is only ever sent for git), so the hook sees exactly the same kind of argv as with `sleep 3 s3cr3t-arg`. The slow wrapper keeps a goblin process alive while sampling. The test asserts that goblin lines were seen and that the secret is visible in `ps`, and `ps` does not truncate when stdout is not a tty. So the test can fail if any argv ever carries the command text.

## Re-review (fix round 1)

Diff checked: `git diff HEAD~1 HEAD` (453830c) and the full `git diff main...HEAD`. I ran `.venv/bin/python -m pytest tests/test_r9_zsh.py tests/test_acceptance_misc.py -q` in the foreground: 9 passed. Afterwards `git status` was clean and HEAD was still 453830c. I also ran a manual re-load matrix with `zsh -f -i` and a stub `goblin`, in the scratchpad, comparing the HEAD~1 hook with the HEAD hook. The case is: load, change X, load again.

| X between loads | HEAD~1 | HEAD |
|---|---|---|
| `TMOUT=600` | off:user-tmout, TMOUT=600, **our TRAPALRM kept** | off:user-tmout, TMOUT=600, no TRAPALRM |
| `unset TMOUT` | **off:user-trapalrm** (our leftover trap) | on, TMOUT=300, our trap |
| `trap true ALRM` | off:user-alrm-trap, TMOUT dropped | same |
| nothing / `TMOUT=300` | on | on |
| user `TRAPALRM(){...}` | off:user-trapalrm, user function kept | same |

### Status of round-9 findings

1. **should-fix, zsh.sh:121-125 (our TRAPALRM swallowing the user's auto-logout): FIXED.** Now, whenever the marker is set, the hook calls `unfunction` on our TRAPALRM if its body contains `__goblin_asleep`, whatever TMOUT is. TMOUT is still dropped only when it equals the marker. A user's own TRAPALRM or `trap … ALRM` is never removed. The matrix above shows that both bad cases (TMOUT changed, and TMOUT unset) are fixed. The two new tests in `tests/test_r9_zsh.py:59-67` pin exactly these cases and would be red against HEAD~1 (F=1, and off:user-trapalrm).
2. **should-fix, 02_build/output/T20.md missing: FIXED.** The note exists. It covers each carry-over item, the AC8 deviation and its reason, the red evidence for each new test, and the known limit.
3. **nit, test_acceptance_misc.py goblin lookup: FIXED.** The file now uses `goblin_bin.GOBLIN` and `bash_bins()[1:]`. The bash params are the same as in `test_acceptance_hooks.py`, and `GOBLIN_TEST_BASH` is honoured.
4. **nit, README.md:137 wording: FIXED.** It now covers both outcomes: the goblin takes over the TMOUT, or it drops it when the user also set `trap … ALRM`.
5. **nit, test_acceptance_misc.py:6 long docstring line: FIXED.** The line is wrapped.

### New findings

1. **nit** `src/prompt_goblin/hooks/zsh.sh:117-120`: the comment still reads as if TMOUT and TRAPALRM are dropped together ("marker + same value + our function body"). Since this fix, our TRAPALRM is removed on any re-load by its body alone, and TMOUT is removed only when it has the same value. **Fix:** split the comment into two lines. One: "our TRAPALRM (body has `__goblin_asleep`) is always removed on re-load, so it can never catch a TMOUT the user set". Two: "TMOUT is dropped only while it still equals the marker".

### Verdict (fix round 1): APPROVED

0 blockers, 0 should-fix, 1 nit (the comment wording; it does not block).
