# Review: round 13 (T24e in prompt-goblin-demo)

Scope: the last commit of `build/t24-page` only (6ccc3b5): `index.html`, `shell.js`, `style.css`, the sleepy change in `sprites.js`, and their tests. All file references are to prompt-goblin-demo. Reference: `01_architecture/output/design-v1.1.md` B.1/B.4/B.5, `tasks.md` T24e, `00_brief/design-goblin.md`, and the real CLI (`mood.py`, `hooks/zsh.sh`).

**Verdict: CHANGES NEEDED (0 blocker, 3 should-fix, 7 nit).**

Run for this review:
- `node --test`: 71 passed.
- The pure shell was probed in Node with command sequences. Quoted results below come from that.
- Small edits were made to a scratch copy to see whether the tests notice. Control edits (`make` exit 0, no initial timer, other media query) did fail the suite, so a surviving edit is a real gap.
- No browser was used here. The coordinator's browser check is taken as given; it does not say whether the page was opened from `file://` with the network off, which the T24e acceptance asks for.

Accepted and not counted: no font files, no GIF mode, reworded help.

## Should-fix

1. **should-fix** `shell.js:172` (`tick`): the old exit badge stays when the goblin falls asleep.
   - `false`, then 20 s idle, shows `goblin@shell [1] (- . -) z $`. The engine returns `badge: null` for this step, but `tick` copies only `display`. In zsh, live sleep redraws the segment from that same result (`hooks/zsh.sh:147`), so the real prompt has no `[1]`. B.4 asks for "sleepy live like zsh".
   - Fix: also set `st.badge = r.badge` in `tick`, and test `false` + `tick(20)` gives `prompt().code === ''`.
2. **should-fix** `index.html:22`, `shell.js:227-231`: mood and exit code are not announced to screen readers.
   - The prompt is `aria-hidden`. The sprite has a correct label, but it is replaced by `innerHTML` outside any live region, so a change is silent. The log gets only the echoed line and the output.
   - After `false` a screen reader hears the old prompt and `false`, with no sign of exit 1 or sad. The `[1]` is first read with the next command's echo. `true`, `clear` and falling asleep have the same gap.
   - Fix: one visually hidden `role="status"` element, set through `textContent` in `paint()` only when the text changes, e.g. `goblin: sad, exit code 1`. Keep the prompt `aria-hidden`.
3. **should-fix** `tests/shell.test.mjs:301` and `:320`: the idle clock wiring and the page wiring are not tested. Each of these edits leaves all 71 tests green:
   - `shell.js:265`, no re-arm on a key: the goblin would fall asleep while someone types without Enter.
   - `shell.js:254`, no re-arm after a command: after waking through a quick button it would not fall asleep again until a key is pressed.
   - `shell.js:246`, only the sprite repainted on sleep: the prompt would keep the old face.
   - `index.html:23`, `id="cmd"` renamed: `mount` would crash on load. The fake document has its own ids and never looks at the HTML.
   - Fix: in the DOM idle test, check that a plain keydown and a quick button each cancel the old timer and leave one live 20 s timer, and check `ids.prompt.textContent` after the timer fires. In the HTML test, check the four ids, `for="cmd"`, and the four `data-cmd` values.

## Nits

4. **nit** `shell.js:153`: the wake line is printed when the goblin does not wake. `sleep`, then `goblin`, prints `*goblin wakes up with a snort*` and `goblin: feeling sleepy`, and the sprite stays asleep. Fix: `wake = asleep && ex.own !== 'sleep' && r.display !== 'sleepy'`.
5. **nit** `shell.js:161` (`ctrlC`): Ctrl-C does not reset the history position. After `a`, `b`, `c`, pressing Up twice, Ctrl-C, then Up gives `a`; a real shell gives `c`. Fix: add a history `reset()` and call it from `ctrlC`. Line 163 there calls `E.step` and drops the result, so it can go.
6. **nit** `shell.js:264-286`: input handling depends on `keydown` alone.
   - The form has no `submit` listener. A soft keyboard that submits without an `Enter` keydown is blocked by `form-action 'none'`, and the command does not run. Fix: run the command from the form's `submit` event.
   - Enter that confirms an IME composition runs the half-typed line. Fix: return early when `e.isComposing`.
   - Pasting with the mouse or dictating does not restart the 20 s clock. Fix: also re-arm on `input`.
   - Ctrl-Shift-C matches `k === 'C'` and is swallowed. Fix: require `!e.shiftKey`.
7. **nit** `shell.js:251`: `submit` always passes idle 0, so waking depends on the timer having fired. If the timer is late (hidden tab, laptop sleep), a command run first gets no snort. Fix: keep the time of the last input and pass the real gap; `run` already accepts it.
8. **nit** `shell.js:78-91`: small differences from the B.4 command table.
   - `rm file` exits 0 silently, and `git` or `git status` exit 0 with text. The table gives 127 for anything not listed. Either is fine, but record the choice in the design.
   - `cat "goblin_snacks.txt"` fails because the quotes are kept, and `git commit -am "hello"` prints `update` instead of the message.
9. **nit** `style.css:24`: the output box scrolls, but has no `tabindex="0"`, so in browsers that do not focus scroll areas a keyboard user cannot read back (Up/Down is history). Fix: add `tabindex="0"`, a label and a focus ring.
10. **nit** `tests/shell.test.mjs:312-336`: some checks are weaker than their names. Adding `script-src * 'unsafe-inline'` to the CSP, emptying the reduced-motion block, making error lines plain output, and changing the love colour all stay green. Fix: compare the whole CSP string, match `animation: none` inside the media block, and assert one `err` class and the seven colour classes.

## Checked, no finding

- Injection: all typed text goes through `textContent`. The one `innerHTML` sink takes the sprite string, whose key is checked against the sprite table.
- CSP: no inline script or style, `connect-src`, `object-src`, `base-uri` and `form-action` are `'none'`. SVG `fill` attributes are not affected by it.
- Engine rules: decay after 3 prompts, snort once, sad/panic over snort, `feed` gives love, empty Enter and Ctrl-C change nothing. Keeping the badge on Ctrl-C matches zsh, where Ctrl-C at the prompt reuses the last segment.
- Typing without Enter while asleep does not wake the goblin. That follows B.4 ("the next command"), which replaces "the next key" in `design-goblin.md`.
- Ctrl-C with selected text is left to the browser. Up/Down keep the draft line. Tab is not trapped.
- Reduced motion stops the shake. The moved sleepy "z" stays inside the 16x16 grid and no longer covers the ear; its test compares it with every fixed part.

# Re-review (fix round 1)

Scope: the last commit of `build/t24-page` (87b99d1) only: the findings above, plus anything new in that diff.

**Verdict: APPROVED (0 blocker, 0 should-fix, 4 nit).**

Run for this re-review:
- `node --test`: 82 passed.
- 18 small edits, each in a scratch copy (deleted afterwards), to see whether the tests notice; an unedited control copy passed.
- The page code was driven in Node with a fake document for the typing and idle cases.
- No browser was used here. The coordinator reports a real-browser check over local http.
- **Still open, with the owner:** the T24e acceptance check of opening the page from `file://` with the network off.

## Earlier findings

| # | Status | Evidence |
|---|---|---|
| 1 badge on sleep | fixed | `shell.js:173` copies the engine's badge; removing it fails 3 tests |
| 2 screen reader | fixed | `role="status"` line, set through `textContent` only when the text changes |
| 3 untested wiring | fixed | all four edits named in the finding now fail the suite; the fake document is built from the real `index.html` |
| 4 false wake line | fixed | `shell.js:154` |
| 5 Ctrl-C history | fixed | `shell.js:164`; the unused engine call is gone |
| 6 input handling | mostly fixed | submit, `input` and Ctrl-Shift-C are done; composition is nit A |
| 7 real idle time | partly fixed | works for quick buttons and a bare Enter, not for typed commands: nit B |
| 8 command table | skipped | design choice, not counted; the choice should still be noted in the design |
| 9 output focus | fixed | `tabindex`, label and focus ring |
| 10 weak checks | partly fixed | CSP and reduced motion are now caught; the rest is nit C |

## Remaining nits

A. **nit** `shell.js:314` and `:285`: the composition guards have two gaps.
   - The form's `submit` listener ignores the event while `composing` is true. A soft keyboard that keeps a word in composition and submits before `compositionend` gets no reaction: in the Node probe the command did not run and the text stayed. Whether a real phone keyboard does this was not checked. Fix: drop the guard on line 314, since a submit event is already a request to run; try one command on an Android phone.
   - Safari can send `compositionend` before the confirming Enter, with `isComposing` false and `keyCode` 229. That order still runs the half-typed line in the probe. Fix: also return early when `e.keyCode === 229`.
B. **nit** `shell.js:274` (`touch`): with a late timer, the first typed key resets `lastActive`, so the gap is lost before Enter. Probe: 60 s gap, type `true`, Enter gives `ok`; Enter alone on the same text gives `snort`. Fix: in `touch`, if the gap is 20 s or more, call `sh.tick(gap)` and `paint()` before updating `lastActive`.
C. **nit** `tests/shell.test.mjs`: these edits leave all 82 tests green.
   - `shell.js:274`, `lastActive` not updated on a key: someone who types for over 20 s would get a false snort. `shell.js:268`, not updated after a command, also survives.
   - `shell.js:285` and `:314`, either use of `composing` removed.
   - Error lines shown as plain output, and the love colour changed in the class map or in the CSS (left over from finding 10).
   - Fix: add a test that types a key at 15 s and runs `true` at 25 s without a snort, one for the composition events, and assert one `err` line and the colour class of each mood.
D. **nit** `tests/shell.test.mjs` ("a late timer still gives a snort"): the first two cases check `pet` giving love and `norminette` giving no wake line, not a snort. The second one moves the clock 25 s and asserts the line is absent, which reads as the opposite of the title. Fix: keep the third case, and move or rename the others.

## Checked, no new finding

- One Enter runs one command: the keydown handler prevents the default, so the form does not submit as well. Quick buttons are `type="button"` and outside the form.
- The status text is built from the mood and a number, never from typed text. There is no new HTML sink, and the CSP is unchanged.
- The added lines contain no local paths or email addresses.
