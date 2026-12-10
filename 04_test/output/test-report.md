# Test report - round 6 (T12, tests/test_acceptance_hooks.py): mutation check

Verdict: PASS. Every criterion went red under its break and green after restore.

Normal runs (restored tree): acceptance file 29 passed; with GOBLIN_TEST_BASH=/bin/bash 29 passed; full suite 500 passed, 1 skipped, 1 xfailed.

| Criterion | Temporary break (one edit, undone) | Tests red | Result |
|---|---|---|---|
| AC1 | cli.py `cmd_init` writes "" | 6 of 7 (installed + dev init, zsh/bash/bash-/bin/bash; the wheel-install test is not about output) | bites |
| AC2 | mood.py `badge_for` never returns a badge | 3 (false_is_sad_with_badge, all shells) | bites |
| AC2 | mood.py `classify` non-zero -> "ok" (never sad) | 6 (both AC2 tests, all shells) | bites |
| Q3 | mood.py snort trigger set includes "sad" | 3 (false_after_idle_gap_is_sad_without_snort, all shells) | bites |
| AC5 | zsh.sh sends `--idle-s=0` (zsh never snorts) | 2 (snort_after_idle[zsh], zsh_falls_asleep) | bites |
| AC5 | bash.sh `__goblin_idle=0` (bash never snorts) | 2 (snort_after_idle[bash], [bash-/bin/bash]) | bites |
| AC5 | zsh.sh live sleep disabled (`&& false`) | 1 (zsh_falls_asleep) | bites |
| AC5 | zsh.sh idle clock not reset after a command | 3 (snort_after_idle[zsh], time_inside_a_command[zsh], zsh_falls_asleep) | bites |

No criterion stayed green under its break. Script: scratchpad mut.py (applies one replace, runs `-k <ac1|ac2|q3|ac5>`, restores original text in a finally block).

Restore proof: `git diff --stat -- src tests` is empty after the run. Mid-run `git diff --stat` showed only 03_review/output/{check,review}.md changed; that is the parallel reviewer's work, not mine.
