# Review: Round 16, T26b findings (pixel goblin without thin lines)

Scope: `git diff origin/main...HEAD` on `build/round-16`, 3 commits up to 467d87f. Reference: `design-t26.md` section 4.

**Verdict: APPROVED (0 blocker, 0 should-fix, 3 nit).**

## Findings

1. **nit** `01_architecture/output/design-t26.md:206`: section 8 still says "Not seen in a real terminal yet", but section 4 now describes three looks by the owner. Suggestion: say it was seen in macOS Terminal, and which terminals are still untested.
2. **nit** `01_architecture/output/design-t26.md:74-79`: section 2 says the test keeps `sprites.py` equal to `sprites.js` and does not mention `TERMINAL`. Someone who changes the demo sprite would not learn there that `TERMINAL` is drawn on top and may need a change too. Suggestion: one sentence pointing to section 4.
3. **nit** `src/prompt_goblin/sprites.py:41`: "the ears start and end one pixel lower" holds only for the outer column at the start: x 0 and 15 now start at y 6, while x 1-2 and 13-14 still start at y 4. The design doc has the exact coordinates. Suggestion: "the ears' outer column starts, and the whole ear ends, one pixel lower".

## Checked

| Check | How | Result |
|---|---|---|
| `rows()` / `_grid` | all 7 sprites at levels 24 and 256, decoded to 16x16 and compared with `sprites.js` plus the listed changes | equal |
| Face unchanged | pixels x 3-12, y 4-11 of each sprite compared with `sprites.js` | no difference |
| `sprites.js` copy | `cmp` with the demo; not in the diff | same |
| Half blocks left | printed cells of every sprite | `▀` never; `▄` only in the face and the sleepy "z" (and the snort puffs, which status never shows) |
| Reverse video | code read and decoded; only for cells with just a top pixel, and each sequence starts with `0`, so it cannot leak into the next cell or the text | correct |
| Size | longest sprite 817 characters (panic, 24-bit) | under 1 KB as documented |
| Piped and text-face output | `cli.py` is not in the diff; a pipe returns before `sprites` is imported; `test_status_pixels.py` | unaffected |
| Prompt hot path | importing `cli` does not load `sprites`; the only import is inside `_status_head`; `test_hotpath.py` still forbids it (read, not run here) | correct |
| Python 3.9 | `rows` for all sprites on 3.9.6 | works |
| Mock-up, section 4 table, README, AGENTS.md | mock-up compared with the real happy sprite | match, apart from the nits |
| Privacy | diff searched for local paths and emails; commit authors and messages read | clean |

Tests run: `test_sprites.py`, `test_t26_acceptance.py`, `test_status_pixels.py`: 109 passed. The full suite was not part of this review.

## Would the tests catch a regression?

Each fault was put into a scratch copy. Only the 69 tests that import the module directly ran there, without the CLI tests.

| Fault | Tests that fail |
|---|---|
| reverse video removed | 2 |
| `TERMINAL` not applied | 8 |
| chin shadow line removed | 8 |
| upper half block back for two-colour cells | 19 |
| top and bottom colours swapped | 3 |
| chin corner one pixel off | 8 |
| ear one pixel too wide | 8 |
| wrong 256-colour index for the head | 1 |

Drawing `TERMINAL` before the face instead of after it fails nothing. That is correct: the two do not overlap, so the pixels are the same.

Not checked: how it looks in a real terminal. That is the owner's last look (T26b).
