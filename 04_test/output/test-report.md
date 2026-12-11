# Test report - round 9 (T20), commit c7864b7, branch build/round-9

Verdict: PASS. No gap found; no new tests added; src/ untouched; nothing committed.

## Commands
| Command | Result |
|---|---|
| `.venv/bin/python -m pytest tests/test_acceptance_misc.py tests/test_r9_zsh.py tests/test_r9_core.py -q` | 11 passed, 0 failed (18 s) |
| `GOBLIN_TEST_BASH=/bin/bash .venv/bin/python -m pytest tests/test_acceptance_misc.py tests/test_r9_zsh.py tests/test_r9_core.py tests/test_acceptance_hooks.py -q` | 29 passed, 0 failed (87 s) |

## Criteria
| Criterion | Evidence | Result |
|---|---|---|
| AC7 delete state.json/config.cache.json/events.jsonl, rerun: no stderr, recreated, log 0600 | test_acceptance_misc; by hand (tmp HOME/XDG): state.json and events.jsonl recreated, both 0600, stderr empty. config.cache.json is not written by `goblin prompt` (only by config commands), so it was not present to recreate | pass |
| AC8 `sleep 3 s3cr3t-arg` never visible in goblin process args | test_acceptance_misc (pty + ps sampler) | pass |
| Carry-over: user `trap ... ALRM` between zsh loads -> off:user-alrm-trap | test_r9_zsh; by hand: `GOBLIN_LIVE_SLEEP=off:user-alrm-trap`, `goblin doctor` warns "you have your own `trap ... ALRM`"; without the trap `on` | pass |
| Carry-over: TMOUT equal to ours counts as ours (documented known limit) | test_r9_zsh | pass |
| Carry-over: probe cleanup without rm fork; state parents 0700 | test_r9_zsh | pass |
| Carry-over: no mood event when state save fails | test_r9_core; by hand: state dir chmod 500, 3 prompts: events 1 -> 1, stderr empty | pass |
| Carry-over: GOBLIN_TEST_BASH respected | bash run above, 29 passed | pass |

Manual by-hand runs used a scratchpad HOME/XDG only; real home untouched.
Note: doctor prints a message (not the literal token `off:user-alrm-trap`); the token is in `$GOBLIN_LIVE_SLEEP`.
