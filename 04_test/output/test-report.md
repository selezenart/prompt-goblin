# Test report - round 11 (T22c, T22d, T22e, T24a)

Verdict: PASS

Interpreter: `.venv/bin/python` (system python3 has no pytest). All commands run in the foreground, with stub binaries only: no real osascript, X or home.

## Commands and counts

| Task | Command | Result |
|---|---|---|
| T22c | `pytest tests/test_glance_faces.py tests/test_faces.py tests/test_mood.py -q` | 105 passed |
| T22d | `pytest tests/test_glance.py tests/test_state.py tests/test_config.py -q` | 145 passed |
| T22e | `pytest tests/test_winpos.py -q` | 44 passed |
| T24a | `python3 -I _tools/export_moods.py` (no diff to committed file) + `pytest tests/test_export_moods.py -q` | 4 passed |
| T24a | `python3 -I _tools/links.py` | only the known broken link `docs/goblin.gif` (README.md) |
| extra | `pytest tests/test_r11_extra.py -q` | 66 passed (before fix round 1) |

The full suite was not run.

## Extra probes (tests/test_r11_extra.py)

- Glance reader: garbled and binary lines, a 2 MB noise append, a 1 MB line with no newline, a partial last line completed later, a log replaced with a new inode, a same-inode truncate, a missing file, and bad cursor shapes.
- Garden events: null, string, bool, list, NaN and 1e999 coordinates; unknown change values; `side_for` fallbacks.
- winpos: hanging, garbage, non-zero and `-1743` stubs; no consent in the background; bad tty and bad `garden_seen_ts`.
- State: an old state.json without the new keys loads; invalid new keys fall back.
- Config: invalid `plant_side` values are rejected quietly.

## Failures

None in the original round-11 run.

## Fix round 1

Two intended changes broke 14 of the extra tests. In `test_r11_extra.py` I replaced the `change` values with grow, wilt and replant, and added `test_invalid_change_ignored`. I also shrank `winpos.FOREGROUND_MAC_TIMEOUT` in the hang test. `.venv/bin/python -m pytest tests/test_r11_extra.py tests/test_glance.py tests/test_winpos.py -q` gives 165 passed (extra file: 67).

## Manual

T22g (owner's manual glance check) is not covered here.
