# Test report - round 15 (T26a, commit 8a72638, branch build/round-15)

Verdict: PASS

Full suite (`.venv/bin/python -m pytest`, Python 3.14, run in four foreground parts): 985 passed, 1 skipped, 0 failed.
That is the builder's 939 + 1 skipped, plus 46 new tests in `tests/test_t26_acceptance.py`. The skip is the same one as before the round.
No production code or existing test was edited. No bugs found.

## Criteria

| Criterion (tasks.md T26a, design-t26) | Check | Result |
|---|---|---|
| Acceptance set `test_sprites`, `test_status_pixels`, `test_status_doctor`, `test_r8_e2e`, `test_hotpath` | part of the full suite | pass |
| `goblin status \| cat` byte for byte as before | parent (`git archive 8a72638~1`) vs 8a72638, real CLI: 9 states (fresh, happy with 10^30 counters, sad, panic, sleepy, love, `color = false`, unknown mood, corrupt config) x pipe and file, 3 events each | identical, 0 diffs |
| Same, in a Latin-1 locale with an emoji event | same script | differs only as designed: parent prints nothing, new prints the text with `?` (the section 5 bug fix) |
| Existing status tests not edited | `git diff 8a72638~1 8a72638 --stat` shows only new test files plus one `FORBIDDEN` entry in `test_hotpath.py` | pass |
| `cmp tests/data/sprites.js <demo>/sprites.js` silent | run | pass |
| `sprites` not on the prompt path | `test_hotpath.py` | pass |
| Pixels = demo rects, all moods, both levels | pty run of the real CLI, escape output decoded to a 16x16 grid, compared with rects read by Node from `tests/data/sprites.js`; colour indices from the design table | ok, happy, sad, panic, sleepy, love x 256/24-bit: all equal. snort and unknown key (via `sprites.rows`, snort is never stored): equal. No other escape code than `0;38/48;...` and the reset. New tests: `test_cli_pixels_equal_the_demo_rects`, `test_snort_and_unknown_pixels_equal_the_demo_rects` |
| Sprite conditions (section 3) | edge script and new tests | `NO_COLOR=""` sprite; `NO_COLOR=1`, `TERM` unset/empty/dumb/xterm/xterm-kitty text face; `COLORTERM=TRUECOLOR` (upper case) gives 256; TMUX + `screen-256color` + truecolor gives 24-bit, without TMUX gives 256; `COLUMNS=10` ignored; `LANG=C` without UTF-8 mode draws the sprite (Python coerces to UTF-8, as the design says); Latin-1 and US-ASCII locales give the text face |
| Width | cols 0, 1, 17, 18, 62: text face; 63 (exact need), 64, 200, 1000: sprite. Counters 10^30 and age 10^40 fall back at 80 columns, sprite at 160 | pass |
| Max 17 lines with 5 events | `test_status_is_at_most_17_lines_with_five_events` | pass |
| Failure behaviour (section 5) | corrupt state (garbage, list, empty, NUL), unknown/int/null/snort mood in state, corrupt config, `color = "false"` and `color = 0` (wrong type is ignored, sprite stays), stdout closed (`>&-`) with and without a pty, `| head -c 1`, `2>&-` | rc 0, empty stderr, mood line `ok` where the state is unusable |
| Status stays read-only | fresh HOME, pty run, walk the tree afterwards | no files created |
| Text face per mood | `NO_COLOR=1`: ok, happy, sad, panic, sleepy, love | `mood  <m> (age N)  <face>` as the design mock-up B |
| Python 3.9 (CI) | `/usr/bin/python3` 3.9.6: `import prompt_goblin.cli, prompt_goblin.sprites`, `rows`, `color_level` | pass. The pty tests were not run on 3.9 (no pytest/pexpect there) |

## New file

`tests/test_t26_acceptance.py` (46 tests, pty, skips without pexpect). It fills these gaps in the builder's tests: their pixel tests only checked structure, not the pixels against `sprites.js`; no test for tmux/screen through the CLI, width 0 or tiny widths, huge counters or age, corrupt state or config through the CLI, unknown mood in state, or closed stdout and broken pipe.

## Not tested

- Real terminals (T26b, manual): gaps between rows, contrast, how the exact-fit line (63 columns at 63) wraps.
- tmux (not installed here) and GNU screen as programs: only the `TERM`/`TMUX`/`COLORTERM` values were set.
- Pty tests on Python 3.9; Windows.
- A broken pipe on output larger than the pipe buffer (status output is under 64 KB, so it cannot happen).

## Notes (not failures)

- In a Latin-1 locale, piped output with an emoji event is no longer empty; it now has `?`. This is the intended fix, and the only byte difference from the parent.
- The `mood_age` and counters values have no limit; very large ones just make the sprite step aside.
