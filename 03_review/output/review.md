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

## Re-review (fix round 1)

Commit b720f16, checked with `git diff HEAD~1 HEAD` and `git diff origin/main...HEAD`. Targeted tests in the foreground (`test_glance, test_winpos, test_r11_extra, test_state, test_hotpath, test_export_moods`): 186 passed. The test_r11_extra conflicts from the notes are resolved (the hang test now monkeypatches `FOREGROUND_MAC_TIMEOUT`, not weakened).

**Verdict: CHANGES NEEDED** (0 blocker, 2 should-fix, 4 nit open)

### Status of round-11 findings

| # | Sev | Status | Note |
|---|---|---|---|
| 1 | blocker | fixed | `win/consent.json` keyed by TERM_PROGRAM (`winpos.py:185-212`), set only by a successful foreground osascript, cleared per app on a foreground -1743. Background checks the current `prog` (`:243`). Tests cover same tty/other app and other tty/same app. |
| 2 | should-fix | fixed | `side_for(..., now=None)` returns the default for missing or >24 h `ts`; stale-cache test added. See new nit N3 (future ts). |
| 3 | should-fix | fixed | `FOREGROUND_MAC_TIMEOUT = 60.0` for foreground macOS only; background and Linux keep 2 s. |
| 4 | should-fix | fixed | `encoding="utf-8", errors="replace"`; invalid-UTF-8 xwininfo test added. |
| 5 | should-fix | fixed | `change` restricted to grow/wilt/replant (unknown is dropped, stricter than suggested, fine); `ts` ≤40 printable ASCII; mirrored in `state.load_state`. |
| 6 | should-fix | fixed | One extra byte read at `start-1`; first line kept when it is `\n`. Logic and returned cursor checked. |
| 7 | should-fix | fixed | T22c/T22d/T22e/T24a notes present. |
| 8 | nit | fixed in code | New `no-consent` reason with 60 s TTL. Design A.2 not updated (see N2). |
| 9 | nit | fixed | `locate()` returns `error` for an invalid tty (see N4). |
| 10 | nit | fixed | ISO branch of `_to_epoch` dropped; float-epoch contract documented in `state.py` and the glance docstring. |
| 11 | nit | fixed, with a new issue | Trim re-read via `seen_ts` implemented; see N1. |
| 12 | nit | open | `tests/test_export_moods.py` unchanged; the classify-branch set is still only checked through commands. |
| 13 | nit | partly fixed | Rev. 2.3 entry moved to the top, blockquote joined. Still open: `00_brief/SOW.md:5` ("prompt-goblin is the one that writes events") and `:258` ("garden glyph in the prompt") contradict v1.1; `AGENTS.md:31` still says SOW rev. 2.2. |

### New findings (most severe first)

- **N1 should-fix** `src/prompt_goblin/glance.py:96-98` and `:131-134`: after a trim, old garden events replay when `seen_ts` is the default `0.0`.
  - `DEFAULT_STATE["garden_seen_ts"]` is `0.0`, a valid number, so the re-read branch runs and accepts every event in the new file's last 8 KB with any `ts` > 1970. A user who never took a glance (e.g. events that were all before the first-run jump to end) gets a glance from a days-old event after the next trim. Reproduced: a `wilt` event dated 10 days ago, cursor past it, then `os.replace` with a tail that still holds it → `read_garden(p, cur, 0.0)` returns that `wilt`.
  - The same happens with any old `seen_ts` when the trimmed tail holds events that the cursor already passed but that were never "taken" (e.g. while `garden_glance` was off), so the re-read accepts events of any age.
  - Fix: treat `seen_ts <= 0` as "no seen_ts" (jump to end), and also drop re-read events older than a bound (e.g. older than the old file's last read; simplest: `t < now - SOME_WINDOW` such as 1 h, since trims happen right after a write). Add a test: default `0.0` plus trim does not replay an event the cursor already passed.
- **N2 should-fix** `01_architecture/output/design-v1.1.md:71-80`, `:95`, `:105`: the design still describes the old behaviour that T22f and T25 will build from.
  - A.2 says consent is recorded in the per-tty cache (`"consent": "ok"`, cache content lists `consent`), a 2 s total timeout for every subprocess, and no `no-consent` reason. A.3 has `read_garden(path, cursor)` without `seen_ts` and `side_for` without `now`. Only the implementer notes record the change.
  - Fix (architect): update A.2 (per-app `win/consent.json`, foreground macOS 60 s, reasons `no-consent` 60 s / `denied` 24 h, cache without `consent`) and A.3 (`seen_ts`, `now`, `change` whitelist, `ts` bounds).
- **N3 nit** `src/prompt_goblin/glance.py:150`: a window `ts` in the future is accepted forever (`now - wts` negative). `winpos._fresh` already rejects ages below -5 s; use the same bound here (`not (-5 <= now - wts <= _DAY)`).
- **N4 nit** `src/prompt_goblin/winpos.py:303`: `str(tty).startswith("-")` is dead code, since `ttykey` already requires `^/dev/`. Separately, a tty `/dev/consent` gives ttykey `consent`, so its cache file is `win/consent.json` and `_write_cache` would overwrite the consent file (it can only remove consent, never grant it). Keep the consent file outside the ttykey namespace, e.g. `<state_dir>/win-consent.json` or a name with a character `_TTY_RE` cannot produce, and drop the dead check.

## Re-review (fix round 2)

Commit b404f96, checked with `git diff HEAD~1 HEAD`. Targeted tests in the foreground (`test_glance, test_winpos, test_r11_extra, test_export_moods, test_hotpath`): 177 passed.

**Verdict: APPROVED** (0 blocker, 0 should-fix, 3 nit open)

### Status of open findings

| # | Sev | Status | Note |
|---|---|---|---|
| N1 | should-fix | fixed | `glance.py:96-97` treats `seen_ts <= 0` as no history (jump to end); `:102,135` drops re-read events older than `st_mtime - 24 h`. Tests cover default `0.0`, an old event with an old `seen_ts`, and a recent event that is still read. |
| N2 | should-fix | fixed | Design A.2/A.3/A.4/A.6 now describe per-app `win/consent.json`, the 60 s foreground timeout, `no-consent`, `seen_ts`, `now`, the `change` whitelist and `ts` bounds. Two small leftovers, see R2-1 and R2-2. |
| N3 | nit | fixed | `glance.py:152` accepts `-300 <= now - ts <= 24 h`; future-ts test added. |
| N4 | nit | fixed | tty caches are `win/tty-<key>.json` (`winpos.py:158`), so `/dev/consent` cannot reach `win/consent.json` (test added); dead `-` check removed. |
| #12 | nit | fixed | `test_grid_classify_results_equal_all_branches` checks that the grid hits all 5 classify branches. |
| #13 | nit | fixed | SOW `:5` and `:258` match v1.1; AGENTS.md says rev. 2.3. |

### Judgement on the two choices you asked about

- **300 s future allowance (N3).** Acceptable. The window cache is written and read by the same host, so the only skew is a clock step (NTP, sleep/wake). 300 s tolerates that, and a bad future `ts` only picks the wrong side for one glance. It is looser than `winpos._fresh` (-5 s), but the two checks protect different things (refresh vs use), so no change is needed.
- **Trim re-read floor = file mtime - 24 h (N1).** Acceptable. The trim rewrites the file, so its mtime is the trim time or later. Later appends only move the floor forward, which drops more, never less. Any replay is bounded to 24 h, the same window `side_for` uses. Leftover, not a finding: an event the cursor passed while `garden_glance` was off, but newer than `seen_ts` and less than 24 h old, can still show once after a trim. The effect is cosmetic and bounded.

### New findings (nits only)

- **R2-1 nit** `01_architecture/output/design-v1.1.md` A.2 "Cache:" line still says `<state_dir>/win/<ttykey>.json`; the code now writes `win/tty-<ttykey>.json` (`winpos.py:158`). Fix: change the path and add that the `tty-` prefix keeps tty caches apart from `win/consent.json`.
- **R2-2 nit** `01_architecture/output/design-v1.1.md` A.2 "A bad tty (no `ttykey`, or starting with `-`)": the `-` check was removed as dead code. Fix: "A bad tty (no `ttykey`) → `error`".
- **R2-3 nit** `src/prompt_goblin/glance.py:78-84`: the `read_garden` docstring does not mention the `seen_ts <= 0` rule or the 24 h mtime floor (only design A.3 does). Fix: add one sentence.
