# Test report, round 7 (T15), branch build/round-7

Verdict: PASS

- Scoped run (test_record, test_acceptance_events, test_hotpath): 44 passed.
- Full suite: 515 passed, 1 skipped, 1 xfailed (335 s).
- New `tests/test_r7_contract.py` (zsh + bash): 2 passed; 5 consecutive runs all green.
- ~/.local/share/useless-friends does not exist afterwards; HEAD unchanged, no production files touched.

| Criterion | Test | Result |
|---|---|---|
| AC3 norminette fail -> panic + event errors:null | test_acceptance_events::test_ac3 (zsh, bash) | pass |
| AC4 commit -> love + commit event; 127 -> name null | test_acceptance_events::test_ac4 | pass |
| AC6 two shells commit -> whole lines | test_acceptance_events::test_ac6 | pass |
| AC7 delete state/cache/log -> recreated, 0600 | test_record / full suite | pass |
| T15 record cases (127, 130, events=false, no state.json, message null) | test_record.py, test_hotpath.py | pass |
| Section 6 contract: every line valid JSON, v==1, ISO ts with offset, source, only documented events/fields/types, line < 4 KB, file 0600, dir 0700 (created by goblin at default XDG path) | test_r7_contract (zsh, bash) | pass |
| Section 8 privacy: marker s3cr3t in args of ok/fail/unknown/leading-space (bash HISTCONTROL=ignorespace)/norminette/pet/sleep never in log or state/config | test_r7_contract | pass |

Notes: all four event types (command, commit, norminette, mood) were produced in the mix. The leading-space command leaves no trace in the log. One first-draft failure was a test artifact (`git log` opened a pager under TERM=dumb in zsh), fixed with `--no-pager`; not a product defect. Manual: none needed this round.
