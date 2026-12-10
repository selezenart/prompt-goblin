# Test report, build round 2 (branch build/round-2)

Verdict: PASS. Full suite `.venv/bin/python -m pytest -q`: 158 passed, 0 failed, 0 skipped (145 existing + 13 new in `tests/test_r2_extra.py`). All tests ran in tmp dirs (conftest XDG isolation; Session uses its own HOME/ZDOTDIR).

## Per-task acceptance
| Task | Acceptance command | Result |
|---|---|---|
| T03 | `pytest tests/test_mood.py` (38 passed); `python3 -I` import check prints `False False` | PASS |
| T04 | `pytest tests/test_faces.py` (26 passed) | PASS |
| T05 | `pytest tests/test_state.py` (15 passed) | PASS |
| T07 | `pytest tests/test_words_zsh.py tests/test_hook_zsh.py` (41 passed, zsh present) | PASS |
| T13 | `pytest tests/test_events.py` (19 passed) | PASS |
| T14 | `pytest tests/test_gitinfo.py` (6 passed) | PASS |
| T17 | ci.yml keyword assert exits 0 | PASS |

## Criteria coverage
| Criterion | Test | Result |
|---|---|---|
| Two processes append: intact lines (T13, SOW 6) | test_events::test_parallel_appenders (2x500); r2: test_three_processes_large_lines_intact (3x150 lines near 4 KB cap, multibyte) | PASS |
| 0700 / 0600 (T05, T13, SOW 7) | test_state::test_roundtrip_modes..., test_events::test_perms_*; r2: test_state_dirs_0700_files_0600_via_real_save | PASS |
| w1/w2 empty at exit 127 (Q1) | test_hook_zsh::test_exit_127_sends_empty_words | PASS |
| Full command line never in argv (SOW 8, hook side) | test_hook_zsh::test_argv_privacy; r2: test_stub_argv_never_has_full_command_line (every stub call matches a flag whitelist, no secret text) | PASS |
| w2 only for git commit/push | test_words_zsh table; r2: test_w2_only_for_git_commit_push | PASS |
| Python 3.9 syntax, `__future__` import (design 2) | r2: test_py39_syntax_and_future_import (7 modules) | PASS |
| mood.py pure imports | T03 acceptance command, test_mood | PASS |
| CI matrix, zsh install, no timing, bash 3.2 step | r2: test_ci_workflow_details | PASS |
| Tests never touch real home | r2: test_conftest_isolates_home | PASS |
| SOW 1, 2 (zsh part) | hook tests with stub: segment on first prompt, `false` -> exit=1, empty Enter no call | PASS (stub only) |

## Deferred
- SOW 1 (pipx install, bash), 2 end-to-end with real CLI, 3, 4, 6 (real shells), 7, 8 (`ps` sampling): need T06 CLI, T09 bash hook, T15, T12, T20.
- SOW 5 (idle/TMOUT, vim 10 min): T10 and owner manual run.
- SOW 9 (p95 < 50 ms on 42 machine): T08, owner.
- SOW 10 README: T18 (owner adds GIF; README not in round-2 scope).
- T17 first green CI run: needs owner to push.
- Not run: macOS `/bin/bash` 3.2 variants (no bash hook yet).
