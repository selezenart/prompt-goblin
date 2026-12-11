# Review: round 11 (T22a, T22c, T22d, T22e, T24a)

Branch `build/round-11`, diff `origin/main...HEAD` (673e8fc). Reference: `01_architecture/output/design-v1.1.md` (approved, §F), `tasks.md` Milestone 5, SOW rev. 2.3.

**Verdict: CHANGES NEEDED** (1 blocker, 6 should-fix, 6 nit)

Targeted tests run in the foreground: `test_glance, test_glance_faces, test_winpos, test_export_moods, test_hotpath, test_state, test_config, test_faces, test_mood`: 300 passed. A fresh export written to the scratchpad is byte-identical to the committed `02_build/output/goblin-moods.js`. `_tools/links.py`: only the known `docs/goblin.gif` is broken.

What is fine: `glance.py` imports only `os`/`json`, and the unchanged-file case is one `stat` with no `open` (tested). A FIFO or device in place of the log is never opened, because its size is 0. Hostile JSON (deep nesting, NaN/inf, bools, huge ints) is caught or nulled. winpos uses argv lists, `stdin=DEVNULL`, one 2 s shared deadline, `start_new_session` + `killpg`, and passes the tty to osascript only as an argument (the script is a constant). The cache dir is 0700 and files are 0600 via `atomic_write_json`. Nothing leaves the machine. Old state files and old `config.cache.json` files (missing keys, so they get recompiled) still load. Export is deterministic, and the stale-file test message says "re-export ... and copy into the demo". The SOW §6 `garden` row matches design A.1 word for word.

## Findings (most severe first)

1. **blocker** `src/prompt_goblin/winpos.py:213-214` and `:279-286`: macOS consent is stored per tty and is not tied to the terminal app.
   - Problem 1: `consent: "ok"` lives in `win/<ttykey>.json`, and `_locate_mac` trusts it for whatever `TERM_PROGRAM` is current. macOS reuses tty names. A `ttys003` cache granted by `doctor` in Terminal.app therefore lets a later background `record` in iTerm2 on `ttys003` run `tell application "iTerm2"`, which can show the Automation consent dialog from a background job. That breaks A.2 ("a background job must never pop up a dialog").
   - Problem 2: in the other direction, consent given once by `goblin doctor` only covers the one tty where doctor ran. Every other tab or window stays on the fallback, so on macOS the feature effectively works in one tab.
   - Fix: keep consent per target app, not per tty, e.g. `<state_dir>/win/consent.json` = `{"Apple_Terminal": "ok", "iTerm.app": "ok"}` (0600). Check it in `_locate_mac` against the current `prog`, and clear only that app's entry on a foreground -1743.
   - Tests: Terminal consent does not unlock iTerm2 on the same tty; consent from tty A unlocks background osascript for tty B with the same app.
2. **should-fix** `src/prompt_goblin/glance.py:82-97` (+ `tests/test_glance.py:134-149`): `side_for` ignores how old the cached window is.
   - Design A.4 says to ignore a cached window older than 24 h, and A.8 asks for "a stale cache" row in the `side_for` table. `side_for` has no `now`/`ts` input, and there is no such test. T22f would have to remember this on its own.
   - Fix: take `now` (or `max_age`) and return `plant_side` when `win.get("ts")` is missing or older than 86400 s (`_DAY` is already defined and unused). Add the stale row and a `method: None` row to the table.
3. **should-fix** `src/prompt_goblin/winpos.py:18` / `:272` (doctor path): on macOS, the first foreground osascript usually blocks on the Automation consent dialog.
   - The 2 s deadline then kills osascript while the dialog is still open. Doctor reports `error`, no consent is recorded, and the user has to click Allow and run `goblin doctor` again. Design E only lists "may ask", but this makes the first run fail every time.
   - Fix: let `locate(tty, foreground=True)` use a longer deadline for osascript (e.g. 30 s). Keep 2 s for the background. At minimum, return a reason T22f can print as "allow the dialog, then run `goblin doctor` again".
4. **should-fix** `src/prompt_goblin/winpos.py:126-128`: `universal_newlines=True` decodes with strict errors.
   - Invalid UTF-8 in tool output, e.g. a window title set by any program's escape sequences that `xwininfo` prints on its first line, raises `UnicodeDecodeError` from `communicate()`. The broad `except` in `locate` turns that into `reason: error` instead of trying the next tool, and the child is never reaped.
   - Fix: `encoding="utf-8", errors="replace"` instead of `universal_newlines=True`. Add a test with a stub that prints a `\xff` byte in the xwininfo title.
5. **should-fix** `src/prompt_goblin/glance.py:30-33`: `change` and `ts` are any string, up to about 4 KB, from a shared log that other programs write.
   - They are stored in `state.json` and will be printed by `doctor`'s `garden` line (A.6, T22f). That allows terminal escape sequences from a hostile or garbled line, plus state bloat.
   - Fix: in `_parse`, map `change` to `grow`/`wilt`/`replant`/`other`. Keep `ts` only if it is short (≤ 40 chars) and printable ASCII, else `""`. Mirror the same bounds in `state.load_state` (`state.py:157-159`).
6. **should-fix** `src/prompt_goblin/glance.py:65-71`: when the 8 KB window starts after the cursor, the first line is always dropped, even when `start` falls exactly on a line start.
   - That first line is then complete and may be the only `garden` event.
   - Fix: drop the first line only when the byte at `start - 1` is not `\n`. One extra `os.pread`, or read from `start - 1` and check `buf[0]`. Add a test with the garden line starting exactly at `size - 8192`.
7. **should-fix** `02_build/output/`: there is no implementer note for T22c, T22d, T22e or T24a.
   - `03_review/CONTEXT.md` lists `../02_build/output/T*.md` for this round as input. Deviations and decisions (e.g. the reason `"denied"` for "no consent yet", `garden_seen_ts` as float) are not recorded anywhere.
   - Fix: add `T22c.md`, `T22d.md`, `T22e.md`, `T24a.md`.
8. **nit** `src/prompt_goblin/winpos.py:213-214`: "no foreground consent yet" is reported as `reason: "denied"` and cached for 24 h. `doctor`/`status` then cannot tell it apart from a real -1743. Use a separate reason such as `no-consent`, add it to the A.2 reason list, and decide its TTL explicitly.
9. **nit** `src/prompt_goblin/winpos.py:258-268`: `locate()` does not validate `tty` itself. Only `refresh_if_due` checks `ttykey`. A tty value starting with `-` would reach osascript's argv after `-e script`, where BSD getopt can read it as an option. Return `{"method": None, "reason": "error"}` early when `ttykey(tty)` is None.
10. **nit** Interface for T22f:
    - `state.load_state` (`state.py:160`) keeps `garden_seen_ts` only as a number and silently resets an ISO string to 0.0. `winpos._to_epoch` accepts both, and `glance` gives only an ISO `ts`. If T22f stores the event's `ts` string, `refresh_if_due` never runs.
    - Fix: document in glance's docstring (or the T22d note) that `cmd_prompt` stores `time.time()` when it sees an event, and drop the ISO branch of `_to_epoch` (with its lazy `datetime` import), or test the contract both ways.
11. **nit** `src/prompt_goblin/glance.py:46-51` (design A.3 gap): `events.maybe_trim` replaces the log with `os.replace` (new inode) about once per 2,000 lines, roughly daily per SOW §6. A garden event written between the last prompt and a trim is then skipped by the "inode changed → jump to end" rule. This follows the design but is a silent loss. Accept it and note it in the design, or on an inode change scan only the last 8 KB for a `garden` line newer than the pending one.
12. **nit** `tests/test_export_moods.py:49-70`: the "every classify branch" check (B.2 item 2) is only checked indirectly through command coverage. Assert the set of `mood.classify(...)` results over the grid against the full branch list, so a new branch without a grid row fails.
13. **nit** `00_brief/SOW.md:9-11`: the rev. 2.3 entry sits between rev. 2 and rev. 2.2, and the unquoted blank line after it splits the blockquote. Move it to the top (newest first) with a `>` separator. Lines 5 ("prompt-goblin is the one that writes events") and 258 ("garden glyph in the prompt", a non-goal in design v1.1) now contradict v1.1. `AGENTS.md` "Current state" still says SOW rev. 2.2.

## Interfaces T22f must wire (checked, consistent unless noted above)

- `glance.read_garden(path, cursor) -> (None | {"change","x","y","ts"}, [ino, off] | None)`. `None` cursor when the log is missing. This matches `state` validation of `glance` and `garden_cursor`.
- `mood.glance_display(display, change, side) -> (key, consumed)`. Keys exist in `faces.FACES`.
- `glance.side_for(win, gx, gy, plant_side)`: `win` is the dict from `winpos.read_cache(tty)` (finding 2: no age check).
- `winpos.refresh_if_due(tty, cfg_dict, st_dict)` and `winpos.locate(tty, foreground=True)`. Both never raise.
