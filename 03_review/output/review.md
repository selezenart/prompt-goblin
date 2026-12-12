# Review: round 12 (T22f; T24c, T24d in prompt-goblin-demo)

A = prompt-goblin `build/round-12`, B = prompt-goblin-demo `build/t24-sprites-engine`, both `git diff origin/main...HEAD` (95f5fd9, 43c0849). Reference: `01_architecture/output/design-v1.1.md`, `tasks.md` Milestone 5, `00_brief/design-goblin.md`.

**Verdict: A CHANGES NEEDED (0 blocker, 2 should-fix, 5 nit). B APPROVED (0 blocker, 0 should-fix, 1 nit).**

Both should-fix findings are missing or empty tests. No wrong behaviour was found in the prompt path.

Run for this review:
- A: `test_r11_glance_e2e, test_hotpath, test_r2_extra, test_status_doctor, test_glance, test_winpos, test_export_moods`: 167 passed. Full suite not run. No real `osascript` was run; doctor was probed with a fake `winpos.locate`.
- B: `node --test`: 47 passed (Node 24). All seven sprites were rendered and looked at.

## A. prompt-goblin (T22f)

1. **should-fix** `src/prompt_goblin/cli.py:35` (`_events_path`) and `:44` (`_tty_key`): no test pins the copied rules to their originals.
   - Both copies are needed (`events` and `winpos` are forbidden on the hot path), but if `events.events_path` changes, the prompt silently reads another file and the glance stops working. Every test sets `USELESS_FRIENDS_EVENTS`, so the `XDG_DATA_HOME` and `~/.local/share` branches of the copy are never run.
   - The events paths are equal today in the four environments probed (override, relative `XDG_DATA_HOME`, empty `XDG_DATA_HOME`, nothing set).
   - The tty rules already differ slightly: `_tty_key` accepts non-ASCII letters and digits (`isalnum`) and caps the length at 64; `winpos.ttykey` is ASCII only with no cap. Harmless for real ttys.
   - Fix: a parametrised test `cli._events_path() == events.events_path()` over those environments, and `cli._tty_key(t) == winpos.ttykey(t)` for `/dev/ttys003`, `/dev/pts/4` and the hostile values. Restrict `_tty_key` to ASCII (`c.isascii() and c.isalnum()`).
2. **should-fix** `tests/test_r11_glance_e2e.py:252` and `:271`, `test_doctor_shows_last_garden_event_sanitized` and `test_doctor_direction_uses_cached_window`: neither tests what its name says.
   - The sanitizing test writes the hostile line first and a clean `wilt` after it. Doctor prints only the newest event, so the hostile `ts` is never a candidate for output, and the test would pass with all sanitizing removed. The code itself is right: with only the hostile line, doctor prints "time unknown".
   - The direction test has no window and no cache, so it checks the `plant_side` default. The successful window path of `_doctor_window` (the `x= y= w= h=` row and "plant is N px to the left/right") has no test at all. It gave the right output in the probe.
   - Fix: make the hostile line the last one; monkeypatch `winpos.locate` and `os.ttyname` and assert the window row and the left and right direction rows.
3. **nit** `src/prompt_goblin/cli.py:635`, `_doctor_window` (`px = abs(...)`): a huge integer `x` in the log (e.g. 400 digits) raises `OverflowError`, although the docstring says "Never raises".
   - Both rows become "could not run", and because `rows["r"]` was never stored, `winpos.locate` runs twice (confirmed; on macOS each call may wait up to 60 s). `x = 1e300` prints about 300 digits in the direction row. The prompt is not affected: `side_for` catches it.
   - Fix: compute the direction row in a `try` that falls back to `plant_side`, and pass it through `_clean` too.
4. **nit** `src/prompt_goblin/cli.py:72`, `_apply_glance` (`if cur is not None`): the known open gap. With no cursor and no log file, the first garden event can be skipped.
   - Accepted for this round: it can lose one event, once, per new log. With `events = false` it is certain rather than rare, because commit-garden then creates the log and its first event is always skipped.
   - Fix later: when the file is missing and there is no cursor, save `[0, 0]`, and let `read_garden` treat exactly that as "read from the start".
5. **nit** `src/prompt_goblin/cli.py:579`, `_chk_garden`: only the last 64 KB of the log are searched, so after a few hundred commands a working setup gets "no garden events seen (commit-garden v1.1 not running?)". Fix: say "no recent garden events" when the file is larger than the tail.
6. **nit** `src/prompt_goblin/cli.py:581`, `_chk_garden`: design A.6 shows the monitor name (`on "DELL U2720Q"`), which is not printed. Dropping it is safe (untrusted text). Fix the design line, not the code.
7. **nit** `README.md:136`, "Privacy", first bullet: "Only the exit code, the first word, ... leave the shell" is no longer complete, since the tty name is passed too. The "Garden glance" section says so; add it here as well.

### Checked, no finding
- Hot path: `prompt` imports `glance` (os/json) only on real commands with the glance on; `winpos`, `subprocess` and `events` stay out. An unchanged log costs one `stat` (unit test makes `open` fail).
- Consent: `prompt` has no route to `osascript`. `record` calls `refresh_if_due`, which uses `foreground=False` and needs stored consent for the current `TERM_PROGRAM`. Only `doctor` runs in the foreground.
- Precedence: the glance shows only over ok/happy/love and is consumed once. Snort, sad and panic postpone it. Empty Enter, `goblin` commands and signal exits neither read nor consume. Mood and decay are untouched.
- A hostile `--tty` cannot leave the `win/` folder. Both hooks quote `--tty`. bash keeps only `/dev/*`, forks `tty` once at load, and uses no bash 4 syntax; the e2e cases pass with the system `/bin/bash`.
- AC8: the only new argv content is the tty. The widened allowlist in `tests/test_r2_extra.py` accepts only `/dev/...`.
- README: config keys, faces, fall-back cases and the macOS `goblin doctor` step match the code.

## B. prompt-goblin-demo (T24c, T24d)

8. **nit** `sprites.js:18-19`, `sleepy`: the "z" does not read as a z.
   - Its three rects at (12,3)-(14,5) are drawn over the corner of the head and the right ear, so it looks like a grey patch. The spec's "a z at (12,3), size 3" may mean SVG text with its baseline at y=3, i.e. above the head.
   - Fix: move it up to rows 0-2 (`[12,0,3,1] [13,1,1,1] [12,2,3,1]`), clear of head and ears, and note it in `design-goblin.md`. The owner's eye decides.

### Checked, no finding
- `engine.js` matches `mood.py` branch by branch (`classify`, `badge_for`, `step`, `force`, config validation) and passes every exported case. Faces, defaults and signal exits all come from `goblin-moods.js`, which is byte-identical to the export in prompt-goblin.
- The `rm` flag scan matches the bash hook's forms, including separators and `--`.
- Sprite rects and colours match `design-goblin.md` and design B.3 for all seven moods.
- `renderGoblin` inserts only static table values. The mood name is used only after an own-property check, so `__proto__` and unknown keys give the `ok` sprite.
- No `fetch`, modules, storage or external URLs (only the SVG namespace). Plain scripts on `window`, so `file://` is fine. There is no page to open in a browser until T24e.

Both diffs: no real names, private emails or local paths; commits use the GitHub handle and noreply address.

## Re-review (fix round 1)

Scope: part A only, `git diff HEAD~1 HEAD` (6dded3a). This section replaces the part A verdict at the top.

**Verdict: A APPROVED (0 blocker, 0 should-fix, 3 nit).**

Run: `test_r11_glance_e2e, test_glance, test_hotpath, test_status_doctor`: 131 passed. Full suite not run.

| Finding | Status |
|---|---|
| 1 duplicated rules not pinned | fixed: both copies are compared with their originals (5 environments, 25 tty values); `_tty_key` is ASCII only |
| 2 doctor tests that tested nothing | fixed: the hostile line is the newest; the window row and both direction rows are asserted |
| 3 huge coordinate in doctor | fixed: dropped in `glance._parse` (above 1e9); `locate` runs at most once per doctor run |
| 4 first event skipped with no cursor and no log | accepted, now in README "Known gaps" |
| 5 "no garden events seen" wording | fixed in code, see nit R2 |
| 6 monitor name in design A.6 | fixed |
| 7 README privacy bullet | fixed |

### The change to `tests/test_r5_e2e.py`

**It does not hide a real product bug in what these tests check.** `R()` waits for a new probe line, not for a particular face, and the probe is written by the shell once per prompt, after the goblin has set its segment. If that new line has the wrong face, the test still fails.

Checked with scratch tests (not committed), on `/bin/bash` and zsh:
- Goblin made to treat the command after `goblin sleep` as a `goblin` command (gives the same symptom, sleepy instead of snort): the new test fails in both shells.
- `goblin prompt` made to fail on that command (empty segment): the new test fails in both shells.
- Forced race in bash (one stray prompt marker, `goblin prompt` slowed by 1.5 s): the old `R()` reads the old sleepy line, the new `R()` reads snort. This is exactly the reported symptom, so the test race is a sufficient explanation. It is not proof that this is what happened in the failed runs, because the stray marker was injected.

`idle_minutes=1` is also safe, and makes the test stricter: with 3 s, a slow run could get snort from the idle gap alone; now snort can only come from waking after `goblin sleep`. The idle gap itself is still tested at 3 s by the `ac5` tests.

What it does loosen: a prompt up to 5 s late no longer fails here. These tests never set a speed limit; `test_hotpath` covers the hot path.

### Nits

- **R1 nit** `tests/test_r5_e2e.py:145` (`R`): when no new probe line comes within 5 s, `R` returns silently and `last()` gives the old line. Where two steps in a row expect the same face (zsh `goblin pet` then `goblin feed`, both love), a missing prompt would pass. This gap existed before the change. Fix: `assert len(probes(s)) > n, "no new prompt after %r" % line` after the loop.
- **R2 nit** `01_architecture/output/design-v1.1.md:170`: still shows the old text "no garden events seen"; the code now says "no garden events in the last part of the log". Fix the design line.
- **R3 nit** `tests/test_r11_glance_e2e.py:290`, `test_doctor_huge_coordinate_and_locate_once`: it calls `_doctor_window` once, so `len(calls) == 1` is always true, and the "run once" logic in `cmd_doctor` is not tested. Fix: make `locate` raise, call `cmd_doctor()`, and assert one call and two "could not run" rows.

No names, private emails or local paths in the diff; the commit uses the GitHub handle and noreply address.
