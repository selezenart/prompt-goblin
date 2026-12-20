# Review: Round 14, T24g (docs/goblin.gif and the script that makes it)

Scope: commit 775bd1f on `build/round-14`: `_tools/record_demo_gif.mjs`, `docs/README-gif.md`, `docs/goblin.gif`, `README.md`, `04_test/output/demo-check.md`, `AGENTS.md`. Reference: `tasks.md` T24g.

**Verdict: CHANGES NEEDED (0 blocker, 2 should-fix, 2 nit).** The committed GIF itself is valid. The findings are about the script's failure paths and about what differs between runs.

Run for this review (Node 24, macOS):
- The real script ran twice with `--out` in a scratch folder: 1280x842, 104 frames, about 45 s for the timed run. No temp profile was left behind.
- The script ran three times with a stand-in for Chrome that fails in different ways.
- The script's `lzw` was checked with a separately written decoder: 6,000 short inputs of every length from 1 to 6,000, and 120 inputs of about 60,000 pixels. There were no mismatches, and the dictionary resets were covered.
- The same decoder read the committed GIF: 104 frames, every frame has the right pixel count and an end code, total 21.38 s, no transparent pixel in the first frame.

## Should-fix

1. **should-fix** `_tools/record_demo_gif.mjs:151-218`: when Chrome crashes, the script can exit 0 with no message, and its temp profile stays behind.
   - **Chrome is killed by a signal at start** (reproduced): no output, exit code 0, no GIF, profile left. `chrome.exitCode` is `null` after a signal, so line 215 waits for an `exit` event that has already happened. Node then runs out of work and quits.
   - **Chrome goes away after connecting** (reproduced): same result. Nothing listens for the WebSocket closing, so the pending `send` never settles and `finally` never runs. An old `docs/goblin.gif` would look freshly made.
   - **Chrome cannot be started**, e.g. the file is not executable (reproduced): there is no `error` listener on the child, so Node dies with a stack trace and the profile is left.
   - **Chrome hangs** (from reading the code): only the start has a time limit. A `send` or the page load can wait forever, and so can line 216, because `kill()` is never followed by `SIGKILL`. Ctrl-C then skips `finally` and leaves the profile.
   - Fix: reject all pending waits on `ws.onclose`, child `exit` and child `error`; give each `send` and the page load a time limit; on line 215 also check `chrome.signalCode`; after a few seconds use `SIGKILL`; run the same cleanup on SIGINT and SIGTERM.

2. **should-fix** `_tools/record_demo_gif.mjs:189-202`: the text cursor still blinks on real time, so runs differ, and the end check depends on machine speed.
   - Three GIFs (the committed one and two new runs) have the same palette and length, but frame delays and some frames differ in each pair. Most of the differing frames are a 2x36 pixel area: the cursor in the input field. The virtual clock does not control it.
   - The loop ends only after 4 equal screenshots in a row (`quiet >= 3`). On a slower machine or with a larger `--scale`, the cursor can change more often than that. The loop would then go on to `MAX_FRAMES` and write a GIF of about 32 s without a warning. This part is from reading the code; it was not reproduced.
   - `docs/README-gif.md:10` says "the timing is the same every time". That holds for the show, not for the cursor.
   - Fix: next to the outline on line 189, set `caretColor = 'transparent'`, or draw a cursor driven by the virtual clock. Throw an error when `MAX_FRAMES` is reached. Then make the GIF again; two runs should be byte-identical, which is also an easy check.

## Nit

3. **nit** `04_test/output/demo-check.md:13`: "looked at frame by frame (6 samples)" contradicts itself. All 104 frames were decoded, but only 6 were looked at. Suggest: "all 104 frames decoded, 6 looked at".
4. **nit** `_tools/record_demo_gif.mjs:141`: every animation gets `currentTime = t`, counted from page load. That is fine for today's only animation, the endless shake. A one-shot animation or a CSS transition added to the demo later would jump straight to its end. Fix: remember the virtual time at which each animation was first seen and subtract it.

## Checked, no finding

- **LZW:** the code size grows at the right moment, and the 4096-entry reset is right.
- **Palette:** at most 255 colours (0-254), so transparent index 255 never clashes.
- **Frames:** the disposal mode fits the "same as before" pixels. Unchanged frames add to the delay, and the last one is held for 2.5 s.
- **Docs:** the size, the 19 s length and "about a minute" match the runs. `demo-check.md` says openly that a real phone and a screen reader were not checked.

## Re-review (fix round 1)

Scope: commit f68dfdc, checked against the findings above, and its diff for new issues.

**Verdict: APPROVED (0 blocker, 0 should-fix, 1 nit left open).**

| Finding | Status | How it was checked |
|---|---|---|
| 1. Silent exit 0 and leftover profile | fixed | Run again with stand-ins for Chrome: killed at start, gone after connecting, not executable, and hung while ignoring SIGTERM (stopped with SIGINT, ended by SIGKILL after 5 s). Each exits 1 with a message and leaves no profile or GIF; the hung process was gone too. The 5-minute limit was only read, not waited for. |
| 2. Cursor blinking on real time | fixed | By reading: the cursor no longer blinks, and reaching `MAX_FRAMES` is now an error. The two byte-identical runs are the coordinator's evidence; the real script was not run again here. |
| 3. "Frame by frame (6 samples)" | fixed | The report now says every frame decodes and 6 were looked at. |
| 4. One-shot animations (`currentTime = t`) | left open, nit | Accepted: the demo has no such animation today. |

The new GIF was read with the same separate decoder: 1280x842, 73 frames, all with the right pixel count and an end code, 21.30 s in total. No new issues were found in the diff.
