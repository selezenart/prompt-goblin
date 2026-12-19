# Review: round 14 (T24f and the fonts, prompt-goblin-demo)

Scope: two commits on `build/t24-gif-mode`: 3280ba5 (GIF mode, README, zip) and 8c6fdaa (self-hosted fonts). File references are to prompt-goblin-demo. Reference: `tasks.md` T24f, `design-v1.1.md` B.1, B.5, B.6.

**Verdict: CHANGES NEEDED (0 blocker, 3 should-fix, 5 nit).**

Run for this review:
- `node --test`: 94 passed.
- `mount` was driven in Node with a virtual clock and the suite's fake page, with key events sent to the document and then to the input.
- The README zip command was run in a scratch copy.
- The three woff2 files were decoded to read their name and character tables.
- Small edits were made to a scratch copy to see whether the tests notice.
- No browser was used here. The coordinator's browser check (19.9 s, card height, fonts, no console errors) is taken as given.

## Should-fix

1. **should-fix** `shell.js:202`: Ctrl-C does not stop the show, and it corrupts the recording.
   - Every key with Ctrl held is ignored by `stop`, but the input's own handler still acts on it. Pressed while `true` was being typed, Ctrl-C printed `^C`, set the exit code to 130, and the script went on to the end.
   - Ctrl-C is the usual way to stop something in a shell, and `README.md:18` says any key press stops the show.
   - Fix: let Ctrl-C through, e.g. do not ignore when `e.ctrlKey && !e.metaKey && !e.altKey` and the key is `c`. Add a test. Say in the README that other shortcuts with Cmd, Ctrl or Alt are ignored.
2. **should-fix** `README.md:30-34` and `:53`: two command blocks do not say which repo they run in, and go wrong as written.
   - Refresh block: the first two lines need the prompt-goblin root, so `node --test` on line 33 runs there too. It finds 0 tests there and reports 0 failures, so a bad `goblin-moods.js` looks fine. Fix: `cd <this-repo>` before `node --test`.
   - GIF block: `docs/goblin.gif` belongs to the prompt-goblin repo (B.6). This repo has no `docs/` folder, so ffmpeg cannot write the file here. Fix: say so and write `<prompt-goblin>/docs/goblin.gif`.
3. **should-fix** `tests/gif.test.mjs:60-64`: the real start of GIF mode is not tested. The tests always pass `hash` and `reducedMotion` as options; the page passes neither. Each of these edits leaves all 94 tests green:
   - `shell.js:367`, `location.hash` never read: `#gif` would do nothing on the page.
   - `shell.js:370`, `matchMedia` result replaced by `false`: reduced motion would get the full 20 s show, against the T24f acceptance.
   - The code is correct today: with stubbed `location` and `matchMedia` it played normally, and ran all 8 commands at once under reduced motion.
   - Fix: one test that mounts without those two options and stubs `location` and `matchMedia` on the context.

## Nits

4. **nit** `shell.js:213`: the end of the show does nothing. The last timer runs an empty function, and the `gif` class and the stop listeners stay until a key or click.
   - The quick buttons and the key help stay hidden until then.
   - A command pasted with Cmd-V after the end is lost: Cmd-V is ignored by `stop`, then Enter calls `stop`, which clears the input before the command is read. Pasting `feed` and pressing Enter ran an empty line.
   - Fix: at the end mark the show as finished, and clear the input in `stop` only while the script is still playing. Keeping the `gif` class until the first input is fine for recording. Drop `GIF_END_MS` or give it a job.
5. **nit** `tests/gif.test.mjs:129` and `:170`, weak style and listener checks. These edits also stay green: `.gif .quick .x` (buttons not hidden), `.gif .output` height 36px, and the capture flag removed from the stop listeners. Fix: match the whole `.gif .quick, .gif .foot { display: none; }` rule and a sensible height, and record the capture argument in the fake document.
6. **nit** `README.md:41`: `zip` adds to an existing archive. After a file was renamed, a second run kept the old name in the zip as well. Fix: start the command with `rm -f goblin-demo.zip &&`, and let the test accept that form.
7. **nit** `LICENSE:25-30`, now shipped in the itch.io zip: it says `src/prompt_goblin/hooks/bash-preexec.sh` is included in this package. That file is not in this repo. It looks copied from prompt-goblin. Fix: drop that section, and optionally point to `fonts/OFL-*.txt` instead.
8. **nit** `tests/gif.test.mjs:198`: the zip test copies the whole folder, including an old `goblin-demo.zip` left from a real run. With nit 6 this can fail the test for a stale archive, not for a bad command. Fix: skip `*.zip` in the copy filter.

## Checked, no problem found

- **Idle timer after a stop:** stopped by a click at five points in the script, including while asleep. One 20 s timer was live each time, the goblin dozed off if it was awake, and the next command woke it with a snort and armed a new 20 s timer. After a full run the timer is live too.
- **Timers after a stop:** no script step runs after a stop. The cancelled timer and the `stopped` flag each cover this alone; removing both fails the suite.
- **Idle during the show:** the longest gap between commands is about 3.4 s, far from 20 s.
- **Ignored shortcuts:** Cmd-Shift-5 and lone modifier keys keep the show running.
- **Sequence:** sad [2], ok after three `true`, panic, love, sleepy, snort, as in B.6.
- **Fonts and OFL:** the three licence texts match apart from their header lines and one trailing space. Each has its copyright line, and none declares a Reserved Font Name, so the latin subsets may keep their names. The copyright and OFL link are still inside each woff2. All printable ASCII is covered, and weights 400/400/600 match the CSS.
- **Zip:** 14 files, `index.html` at the root, all three licences included, no tests, `.git` or `AGENTS.md`.
- **`goblin-moods.js`:** identical to the export in prompt-goblin.
- **Privacy:** no local paths or email addresses in the changed text files; commit author is the GitHub handle with the noreply address.

## Re-review (fix round 1)

Scope: commit b87428c in prompt-goblin-demo, against the round 14 findings above, plus new issues in that diff only.

**Verdict: APPROVED (0 blocker, 0 should-fix, 1 nit left open on purpose).**

`node --test`: 98 passed. Each fix in 1, 3, 4 and 6 was undone in a scratch copy, and the suite failed every time. No browser was used for this round.

| # | Was | Now |
|---|---|---|
| 1 | should-fix | Fixed. Ctrl-C stops the show: no further commands, empty input, one live 20 s idle timer. Cmd shortcuts, Cmd-C included, still keep it running. The README states the exception. |
| 2 | should-fix | Fixed. The refresh steps are split by repo, so `node --test` runs here, and the GIF path names the prompt-goblin repo. |
| 3 | should-fix | Fixed. A test mounts without options and covers `location.hash` and `matchMedia`. |
| 4 | nit | Fixed. A command pasted after the end runs. The empty end timer is gone, so the script ends at the `ls` command, at about 18.7 s; the card stays clean until a key or click. |
| 5 | nit | Open, left as is by decision: weak style and listener checks. |
| 6 | nit | Fixed with `zip -FS`. The test rebuilds the zip and checks that a removed file is gone. |
| 7 | nit | Fixed. `LICENSE` is the plain MIT text. |
| 8 | nit | Fixed. The test copy skips `*.zip`. |

New issues in this diff: none.
