# Test report - round 10 (T23: re-loading the rc file stacks faces)

Verdict: PASS

## Commands and counts
| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_r10_reload.py -q` | 4 passed |
| `GOBLIN_TEST_BASH=/bin/bash .venv/bin/python -m pytest tests/test_r10_reload.py -q` | 4 passed |
| `.venv/bin/python -m pytest -q` (full suite) | 597 passed, 1 skipped (7m55s) |
| `.venv/bin/python -B _tools/integration_commit_garden.py` | tests 1-7 PASS; test 8 (contract text diff between the two SOWs) FAIL |

## Manual check (isolated tmp HOME/ZDOTDIR, interactive shell via pty, venv goblin first on PATH)
Script: scratchpad `manual.py`; source rc 3 times, then `false`, `make` in an empty dir, `true`.
- zsh (.zshrc: `RPROMPT="USERRP"`, `eval "$(goblin init zsh)"`): RPROMPT after each step = exactly one face + ` USERRP` ((; _ ;) after false and make, (o . o) after true). `precmd_functions` = `__goblin_precmd` once, `preexec_functions` = `__goblin_preexec` once.
- bash (PS1 `USERPS \$ `): PS1 holds exactly one face + `USERPS $ ` each time ([1]/[2] exit-code badge on failures); `__goblin_preexec`/`__goblin_precmd` registered once each.

## Notes
- Integration test 8 is a pre-existing SOW wording drift (Clock, Reading, Writing, Size rules, `command` event name field), not related to T23. The script rewrote `04_test/output/integration-commit-garden.md`.
- No gap found, so no `tests/test_r10_extra.py` was added. src/ untouched, nothing committed.
