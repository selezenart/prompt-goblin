# Review: Round 15, T26a (pixel goblin in `goblin status`)

Scope: commits 8a72638 and 417a7b2 on `build/round-15`. Reference: `design-t26.md`, T26a in `tasks.md`.

**Verdict: APPROVED (0 blocker, 0 should-fix, 0 nit open).**

## Findings, all closed by 417a7b2 (`src/` did not change)

1. **should-fix, closed** `tests/test_status_pixels.py`, `tests/test_sprites.py`: the `UnicodeEncodeError` fix and the encoding check had no test that runs on Linux CI. Two tests with `PYTHONIOENCODING=latin-1` (terminal and pipe) now cover them without an installed locale. The unit test uses a patched terminal size and has a UTF-8 case that must draw.
2. **nit, closed** `tests/test_sprites.py`: wrong colours went unnoticed. `tests/test_t26_acceptance.py` now decodes the output to pixels and compares them with `tests/data/sprites.js`, for all seven sprites at both colour levels. It parses that file itself and has its own copy of the 256-colour table, so a mistake in `sprites.py` cannot hide in the test.
3. **nit, closed** `README.md:107`: now says "a locale without block characters", which matches the code.

Proof for 1 and 2: each fault was put into a scratch copy, with the real Latin-1 locale test switched off as on a system without that locale. The unchanged copy passes.

| Fault | Tests that fail |
|---|---|
| retry removed | 2 |
| encoding check removed | 2 |
| foreground and background swapped | 14 |
| wrong 256-colour index for the head | 7 |

## Checked, no finding

- **Drawing:** all 7 sprites, decoded at both colour levels, equal the rects. The largest is 983 bytes. `tests/data/sprites.js` equals the demo's file (`cmp`).
- **Conditions:** order and rules match design section 3.
- **Terminal safety:** only fixed SGR codes are added, and every row resets before the text. Event text still goes through `_clean`.
- **Failure behaviour:** any error in the sprite, face or config code returns the plain lines. A pipe returns before the new imports.
- **Retry:** `TextIOWrapper.write` encodes the whole text before it buffers anything, so there is no partial or doubled output, and `\r\n` translation happens once. The retry raised no error for any text codec Python ships.
- **`load_config`:** opens the file for reading only and does not touch the cache.
- **Hot path:** no new top-level import in `cli.py`; `prompt_goblin.sprites` is in `FORBIDDEN`, and `test_hotpath.py` passes.
- **Python 3.9:** status ran on 3.9 in a pty (sprite and text face) and in a pipe.

Run here: `test_sprites.py`, `test_status_pixels.py`, `test_t26_acceptance.py`, `test_hotpath.py`: 106 passed on 3.14, macOS. Not run: the full suite, the new tests on 3.9 or Linux (CI does both), tmux, GNU screen, real terminals (T26b).
