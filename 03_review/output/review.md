# Review: build round 2, fix round 2 (`git diff 32d3057..0381f42`)

Verdict: **APPROVED** (0 high, 0 medium, 0 low open).

## History check
- `git log main..HEAD` holds exactly 3 commits: 352adb9, 32d3057 and 0381f42. All 3 have author and committer `selezenart <artvs14@gmail.com>`. No `s3cr3tB` commits remain, and there are no AI attribution lines.
- Full suite: `.venv/bin/python -m pytest -q`: 168 passed. HEAD was the same before and after the run, which I checked myself as well as through the new session fixture.

## Earlier findings: status
| Finding | Status |
|---|---|
| HIGH tests/test_r2_extra.py:43 committed into the real repo | **Fixed.** `tests/shellpty.py`: shells now start in `<tmp>/work`, with `GIT_CEILING_DIRECTORIES=<tmp>`, `GIT_CONFIG_NOSYSTEM=1` and `GIT_CONFIG_GLOBAL=/dev/null`. `tests/conftest.py` has a session fixture that fails the run if HEAD of this repo moves. The 10 commits were removed by the rebase. |
| LOW missing "Fix round 1" notes | **Fixed.** `02_build/output/T07.md` now has "Fix round 1" and "Fix round 2" sections, and each skip has a reason. |
| LOW `test_ci_workflow_details` passed on a comment | **Fixed** (`/bin/bash` dropped from the required keys). |
| LOW README gap for path-run commands | **Fixed.** README known gaps now say `name: null` for `./a.out`, typos and passwords. |
| Skipped earlier (SHA pinning, race-test nit, default lists to T16) | Accepted; reasons recorded in T07.md. |

## Notes (no action needed)
- The conftest guard only checks HEAD. A test that changed the index or another ref would not be caught, but the cwd and ceiling isolation already prevent that.
- `GIT_CEILING_DIRECTORIES` is defence in depth. The shell's cwd is under tmp and the repo is not an ancestor of tmp, so git cannot reach the repo either way.
