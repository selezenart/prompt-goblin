# Review - build round 6, fix round 1 (T12: M2 acceptance tests)

Diff: `git diff 12b445c..HEAD` (HEAD 81cf34a). Only `tests/test_acceptance_hooks.py` and `02_build/output/T12.md` changed in code and notes.
Run: `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_acceptance_hooks.py` gave 18 passed in 68.7 s. `git status` stayed clean afterwards: nothing was written into the repo.

## Verdict: APPROVED

0 blocker, 0 should-fix, 2 nit.

## Earlier should-fix findings: all 7 fixed
1. **AC5 argv check that could not fail:** fixed. `prompt_idle()` (L164-169) reads `--idle-s=N` from the last `prompt --exit=N` call. The merged snort test asserts `< IDLE_S` before the pause and `>= IDLE_S` after it (L303, L307), and its messages now name `goblin prompt`. The implementer's `--idle-s=0` mutation turning these red fits the code.
2. **Q3 "false after the gap" passing vacuously:** fixed. L279 asserts that the measured gap was at least IDLE_S for the `--exit=1` prompt.
3. **AC1 not checking the visible face:** fixed. `assert_face_in_prompt` (L216-223) checks that the face is in the drawn PS1 text (bash) and in `$RPROMPT` (zsh), and both AC1 tests call it. In zsh the split happens at the first `RP=[`, which is in the echoed command line, so the check reads "face somewhere after the echo". That still fails when placement is removed, as the mutation proof shows.
4. **Skip when setuptools is missing:** fixed. It is now `pytest.fail` (L178). From a fixture this shows as an error, which still fails the run.
5. **3 s idle in tests not about idle:** fixed. `idle_min` defaults to None, so those tests use the 10-minute default (`state.DEFAULT_CONFIG`). Only the four gap tests bake 0.05 min.
6. **Duplicate snort test:** fixed. The two are merged into `test_ac5_q3_true_after_idle_gap_snorts_once`.
7. **`/bin/bash` running twice:** fixed. L45 compares `realpath("/bin/bash")` with `realpath(which("bash"))`. On macOS CI, PATH bash is Homebrew's bash 5, whose realpath is under the Homebrew prefix, so `/bin/bash` 3.2 still runs. On Ubuntu the two resolve to the same file and the duplicate is dropped.

## Earlier nits
- 8 (`probes()` sleep): removed, with a comment on why no wait is needed.
- 9 (shorter waits): done. `idle_gap` is now 3.7 s and the vim `sleep` 4 s. The floor argument for this is in the comment at L160.
- 10 (AC2 decay loop): done. It is exactly 2 more trues, and the exact count is pinned by the Q3 three-trues test.
- 11 (overlap with r5): skipped on purpose. The reason is given in T12.md: these are acceptance-level copies, and the r5 copies can go in T20 if the owner wants each case once. Accepted.
- 12 (stale T12.md): partly done. See new nit 1.

## New findings
1. **nit - 02_build/output/T12.md:4 and :9 are still stale.** Line 4 says "29 tests, each in zsh, bash and bash under `/bin/bash`" (it is now 18 when `/bin/bash` is PATH bash). Line 9 says the install "Skips with 'setuptools missing ...'" (it now fails). Fix: update both lines to match fix round 1.
2. **nit - tests/test_acceptance_hooks.py:45: the dedup ignores `GOBLIN_TEST_BASH`.** It compares `/bin/bash` with `which("bash")`, but `shellpty.Session` runs `os.environ.get("GOBLIN_TEST_BASH") or which("bash")`. With `GOBLIN_TEST_BASH=/bin/bash` exported on a Mac with Homebrew bash, both params run `/bin/bash`: a duplicate run, and Homebrew bash goes untested in that run. CI does not run this file with that variable set, so the impact is local only. Fix: compare against `os.environ.get("GOBLIN_TEST_BASH") or shutil.which("bash")`.
