# Test report, round 8 (T19)

Verdict: PASS

- T19 acceptance (test_status_doctor, test_hotpath, test_cli_prompt, test_record): 77 passed.
- Full suite: 547 passed, 1 skipped (423 s).
- New: tests/test_r8_e2e.py, 17 tests (zsh + bash, real CLI, temp HOME/ZDOTDIR/XDG/cwd, GIT_CEILING_DIRECTORIES, TMOUT=3600 in zsh). 5 runs in a row: 17 passed each.
- Real home untouched (~/.local/state/prompt-goblin, ~/.local/share/useless-friends, ~/.config/prompt-goblin absent; an autouse fixture also checks).

| Criterion | Test | Result |
|---|---|---|
| `events = false` then true, edited while the shell is open | test_events_false_then_true_while_shell_open [zsh,bash] | pass |
| `log_commit_messages = false` end to end (message null, secret not in log) | test_log_commit_messages_false_e2e [zsh,bash] | pass |
| `idle_minutes` change followed (cache, doctor baked idle, `init` first line) | test_idle_minutes_change_followed_in_cache_and_doctor [zsh,bash] | pass |
| doctor in hook: hook/hook-shell ok, shell right, bash-preexec only on bash, exit 0 | test_doctor_inside_hook [zsh,bash] | pass |
| doctor outside hook: fail lines, exit 0, empty stderr | test_doctor_outside_hook_fails_line_exit_0 [zsh,bash] | pass |
| loose modes 0755 dir / 0644 log: warn, doctor changes nothing | test_doctor_warns_on_loose_modes_and_changes_nothing [zsh,bash] | pass |
| doctor timing never touches the session state/config/log | test_doctor_timing_does_not_touch_session_state [zsh,bash] | pass |
| status after commands: mood, counters, recent events, paths, exit 0 | test_status_after_commands [zsh,bash] | pass |
| status with no files: exit 0, writes nothing | test_status_with_no_files_exits_0 | pass |

Observation (not a defect): the shell's own background `record` after `goblin doctor` re-tightens a 0644 log to 0600 (events.append_event fchmod). So the loose-mode "changes nothing" check for the log runs doctor outside a shell writer; in-shell it only checks the warn lines and that the state dir stays 0755.
Manual: none for this round.
