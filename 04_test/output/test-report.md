# Test report - build round 5 (T09, T10, T11, T16)

Verdict: PASS

Branch `build/round-5` (not switched, nothing committed). Shells: zsh 5.9; bash on PATH = /bin/bash = 3.2.57 (both parametrised, so the 3.2 run is covered).

## Counts
- Baseline `.venv/bin/python -m pytest -q -p no:cacheprovider` (before my file): 380 passed, 1 skipped, 1 xfailed.
- New file `tests/test_r5_e2e.py` (real `.venv/bin/goblin`, no stub): 43 passed. Run 5 times in a row: 43/43 passed every time (about 145 s per run).
- Full suite with the new file: see the last line of this report.

## Criteria
| Criterion | Test(s) in tests/test_r5_e2e.py | Result |
|---|---|---|
| AC1 bash: `eval "$(goblin init bash)"` shows the goblin (path bash and /bin/bash 3.2) | test_bash_ac1_init_shows_goblin_real_cli | pass |
| AC1 zsh smoke | test_zsh_ac1_ac2_ac8_real_cli_smoke | pass |
| AC2 bash: false -> sad + [1] on next prompt | test_bash_ac2_false_gives_sad_and_badge_on_next_prompt | pass |
| AC2 bash: decay, non-ok until it returns to ok | test_bash_ac2_decay_non_ok_then_ok | pass |
| AC2 bash: empty Enter changes nothing (state.json, argv, segment) | test_bash_ac2_empty_enter_changes_nothing | pass |
| AC5 zsh: sleeps with no keypress, snort once after | test_zsh_ac5_falls_asleep_without_keypress_then_snort_once | pass |
| AC5 zsh: live sleep fires once per prompt | test_zsh_ac5_live_sleep_fires_once_per_prompt | pass |
| AC5 zsh: time inside a command does not count | test_zsh_ac5_time_inside_command_does_not_count | pass |
| T10: user TMOUT switches live sleep off | test_zsh_user_tmout_switches_live_sleep_off | pass |
| AC5 bash: snort after an idle gap, only once; `--idle-s` >= gap | test_bash_ac5_snort_after_idle_gap_only_once | pass |
| AC5 bash: failure after a gap shows sad, not snort | test_bash_ac5_failure_after_gap_is_sad_not_snort | pass |
| AC5 bash: time inside a long command does not count | test_bash_ac5_time_inside_command_does_not_count | pass |
| bash has no live sleep (no goblin call while waiting) | test_bash_no_live_sleep_without_keypress | pass |
| AC8 bash: no command args in goblin argv | test_bash_ac8_no_command_arguments_in_argv | pass |
| AC8 bash: leading-space command under HISTCONTROL=ignorespace; stale word not reused; HISTCONTROL restored | test_bash_ac8_leading_space_with_ignorespace | pass |
| T11 pet/feed/sleep visible on next prompt, then snort, then ok (bash, both bins) | test_bash_pet_feed_sleep_visible_on_next_prompt | pass |
| T11 same in zsh | test_zsh_pet_feed_sleep_visible_on_next_prompt | pass |
| T16 idle_minutes baked into `goblin init` (bash, zsh); bad values (0, -5, 1441, 99999, nan, inf, string, bool, empty) -> 600; 1440 accepted; missing config / corrupt cache; change picked up; unknown keys ignored | test_config_* (15 cases) | pass |

Deferred as instructed: event log / record events (T15), timing (T08), doctor/status (T19).

## Observation (not a failure, upstream behaviour)
Appending to `PROMPT_COMMAND` AFTER `eval "$(goblin init bash)"` makes bash-preexec miss the first typed command of the session (no record/prompt call for it). Reproduced with the vendored `bash-preexec.sh` alone, with no goblin code (source it, append to PROMPT_COMMAND, the first command gets no preexec). The documented order (user PROMPT_COMMAND first, goblin last) works, which is what the tests use. Worth a line in the README "put it last" note. Repro: `.venv/bin/goblin init bash` in a rc, then `PROMPT_COMMAND="$PROMPT_COMMAND;true"` after it.

## Notes for the next round
- Bash tests read the segment from a PROMPT_COMMAND probe that is defined before the eval. On the very first prompt the probe runs before goblin's precmd, so it sees an empty segment; tests judge the first command's prompt instead.
- Tests use idle_minutes = 0.05 (3 s), tolerant polling, no exact-second assertions.

Full suite with the new file: 423 passed, 1 skipped, 1 xfailed.
