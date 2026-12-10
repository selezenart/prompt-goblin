# Test report - build round 3 (T06: real `goblin prompt` / `goblin init`)

Verdict: PASS

Full suite: `.venv/bin/python -m pytest -q` -> 196 passed, 1 xfailed, 0 failed (baseline 187 passed + 9 new).
New file: `tests/test_r3_zsh_real.py` (pty, real `.venv/bin/goblin` linked/wrapped into a temp bin dir; temp HOME/ZDOTDIR/XDG, temp cwd, GIT_CEILING_DIRECTORIES). Repo HEAD unchanged (conftest guard).

| Criterion | Test | Result |
|---|---|---|
| T06 acceptance: `prompt --exit=1 --w1=false --w2= --idle-s=0` -> `[1]`+sad, plain line `[1] (; _ ;)` | manual run + tests/test_cli_prompt.py | pass |
| T06: `init zsh` output baked header + zsh.sh | test_ac1_init_output_is_baked_and_clean | pass |
| AC1 (zsh): `eval "$(goblin init zsh)"` shows the goblin in a fresh zsh | test_ac1_init_shows_goblin | pass |
| AC2: false -> sad + [1] on the very next prompt | test_ac2_false_sad_on_very_next_prompt | pass |
| AC2: decays back to ok | test_ac2_decay_back_to_ok | pass |
| AC2: empty Enter changes nothing (state.json and segment unchanged) | test_ac2_empty_enter_changes_nothing | pass |
| AC2: empty Enter makes no goblin call (argv-logging wrapper around real CLI) | test_ac2_empty_enter_makes_no_real_goblin_call | pass |
| AC8: no command args in any goblin argv (secrets, unknown word, git commit -m, rm -rf path) | test_ac8_no_command_arguments_in_argv | pass |
| AC8: `ps` during a long command shows no secret arg on goblin processes | test_ac8_ps_during_long_command | pass |
| AC7 (zsh): delete state dir -> no error, state recreated, mood still works | test_ac7_state_and_cache_deleted_no_error | pass |
| AC7: delete config cache -> `init`/`prompt` exit 0, no stderr | test_ac7_config_cache_deleted_init_ok_and_recreated | pass (no error); recreation xfail |

## Gap (not a failure)
`config.cache.json` is not recreated by `init`/`prompt` after deletion (it is only read, defaults used). Recreation belongs to T16 (config refresh). The test is `xfail` for that part; re-check after T16.

## Deferred
- bash hook / bash AC parts: T09
- record / event log (AC3, AC4, AC6, log recreation in AC7): T11, T15
- idle / live sleep and snort timing (AC5, Q3): T10, T12
- timing gate p95 < 50 ms: T08 (42 machine)

## Note: spacing assertion
The reviewer's failure at test_r3_zsh_real.py:100 was my first draft, which asserted the literal `add-zsh-hook precmd __goblin_precmd` (one space) while zsh.sh has two. It is not flaky. It was fixed to the whitespace-tolerant `re.search(r"add-zsh-hook precmd\s+__goblin_precmd", out)`. The file passed 5 runs in a row.
