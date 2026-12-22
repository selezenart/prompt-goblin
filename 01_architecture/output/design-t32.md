# prompt-goblin: design T32 (the goblin always sits above the current prompt; gone on Enter)

Inputs: owner's decision 2026-12-21 (firm), T31b findings, `design-t28/29/31.md`, `hooks/zsh.sh`, `cli.py`, `animate.py`.

**Goal.** zsh: the pixel goblin with its two lines moves (T27 loop of the stored mood) above the current prompt
while the user thinks or types. On Enter the prompt is redrawn without it before the command runs (transient
prompt): one goblin on screen, none in scrollback, no small face beside it or on finished lines.
**Non-goals.** bash (unchanged); new art; snort/glance faces in the big goblin; any change with the key off.

## 1. Prototype (throwaway, zsh 5.9 in a pty, `tests/vtscreen.py` plus a scrollback recorder): 14 of 14 pass
Fake 8-row frames per prompt, ticker 0.1 s. Passed: exactly one goblin after 6 and after 16 commands; none in
scrollback (11 lines scrolled out); no face on finished lines; 60 keys typed 13 ms apart intact; Up twice across
ticks; yank then yank-pop across ticks; empty Enter; a 3-line `for` loop (PS2 lines); Ctrl-L (goblin at top);
`clear`; one ticker process at a time; a 12-line window shows no goblin and keeps the small face. Findings:
- **line-finish works for Enter, not for Ctrl-C.** Ctrl-C at the prompt skips `zle-line-finish` and `send-break`,
  so the old goblin stayed above the aborted line (two on screen). Fix that passed: `TRAPINT` does the transient
  when zle is active and returns `128 + signal` (keeps the default abort); a `line-init` hook re-installs the
  goblin when the new prompt has none (zsh ran the trap after precmd).
- The transient needs `zle .reset-prompt; zle -R` in the line-finish hook; zle moves up to the prompt's first
  row, so the 8 goblin rows are overwritten by the finished line and the command output.
- `add-zle-hook-widget` called from `.zshrc` registers nothing (zle not loaded yet): register in the first precmd.

## 2. Cost per prompt (measured here: macOS, 15 runs, median)

| | today (`redraw` on) | T32 |
|---|---|---|
| every prompt | `goblin prompt --mood-line` 21 ms | `goblin prompt --head` 21 ms (+ two string formats) |
| prompt after a mood change | + `status --brief` 36 ms | nothing more |
| ticker | none | one zsh fork, start + stop 0.5 ms; frame compose 0.04 ms |
| shell start | greeting 36 ms (only with `greet`) | `status --frames` 36 ms (all six moods; replaces the greeting process) |

So: no Python process per prompt beyond today's one, and the 36 ms mood-change cost goes away. Hot path: no new
import (`faces` is already imported; `_status_lines` is two string formats in `cli.py`).

## 3. Mechanism

1. **Frames once per shell: `goblin status --frames [--wake]`** (replaces `--live`). Wakes as T29 when asked, then
   prints, if the sprite can be drawn (colour level > 0, config `color` true, the half block encodes):
   `pgframes 1`, then per mood (fixed order, all six) a line `mood <name> <right> <d1> <d2>...` (`right` = largest
   shift of the loop, durations in hundredths) and 8 lines per step: the sprite part of `animate._lines` with an
   empty head, `%{...%}` around escapes and `%` doubled; rows 4-5 end with the `GAP - right` pad. Else nothing.
   Sprites depend only on mood and colour level, both fixed per shell, so this one call covers the whole session.
2. **Text per prompt: `goblin prompt --head`** (new bool flag; implies `--mood-line`): after the three lines it
   prints line 4 = the badge segment alone (`faces` escaping and colour, empty without a badge), lines 5-6 =
   `_status_lines` of the state as saved by this prompt. Without the flag output is byte for byte unchanged.
3. **precmd (zsh, key on, goblin wanted).** Stop any ticker. Compose step k = sprite rows + text (`%`-doubled) on
   rows 4-5. Show only if: frames cached for the mood, `LINES >= 14`, `SIZE + GAP + right + longest text <=
   COLUMNS`, the shell is not marked off (§3.7). Then `base=$PROMPT` (the user's), `PROMPT=step1 + newline + base`,
   `RPROMPT = badge + user's rest` (no face), start the T31 ticker (`exec {fd}< <(...)`, pid line, `zle -F`).
   Otherwise `__goblin_apply` as today (small face). Every PROMPT we set is remembered in `__goblin_lset`.
4. **Ticker handler**: T31's `__goblin_ltick` kept (skip frames after completion widgets, plain `zle -F` handler so
   LASTWIDGET and yank-pop survive). Changes: on resize, drop the goblin for this prompt (PROMPT=base, small face
   back, `reset-prompt`); EOF at the deadline leaves step 1 still.
5. **Transient (`__goblin_lfinish`, zle line-finish; also `TRAPINT` when zle is active).** Stop the ticker; if
   `PROMPT == __goblin_lset`: `PROMPT=base`, `RPROMPT` = the user's rest only (no face, no badge),
   `zle .reset-prompt; zle -R`. Empty Enter and multi-line commands go through the same path (first line only).
   `preexec` stops again (idempotent) and restores PROMPT if it still holds our value.
6. **Sleepy time.** The ticker's deadline = `__GOBLIN_IDLE_S` (600 s if idle is off). With live sleep, `TRAPALRM`
   puts the sleepy loop's first step (the "z" face) with the current text in PROMPT, stops the ticker and
   `reset-prompt`s; RPROMPT stays without face. No process runs while the user is away.
7. **Themes.** Off for the shell (small face as today) when `__GOBLIN_PLACEMENT=none`, or powerlevel10k
   (`_p9k_precmd` defined) or starship (`starship_precmd` defined) is loaded at init. Generic guard: `line-init`
   finds `PROMPT != __goblin_lset` while a ticker runs (a later precmd rebuilt it) -> stop, small face back,
   mark off for this shell.
8. **Start of a terminal.** Init statement: `out=$(goblin status --frames ${greet-and-new-tty:+--wake})`, parsed into
   arrays; nothing is printed when frames exist (the first prompt shows the goblin). If empty and greeting: the
   still `status --brief` greeting as T28 (already woken). Ctrl-C trap: installed only if the user owns no `TRAPINT`
   or `trap ... INT` (same file probe as ALRM); removed on re-load like TRAPALRM (body marker).

## 4. Edge cases

| Case | Result |
|---|---|
| Enter, empty Enter, multi-line, `clear`, full-screen apps | transient before the command; new goblin at the next prompt |
| Ctrl-C at the prompt | transient by `TRAPINT`; with the user's own INT trap: that frame stays (documented) |
| Ctrl-L | goblin redrawn at the top with the prompt |
| window under 14 lines, too narrow, `NO_COLOR`, `color = false` | no goblin, small face |
| resize while it shows | goblin dropped for this prompt; the next prompt decides again |
| edit buffer taller than `LINES - 10` | goblin dropped in `line-pre-redraw` (its top would scroll out of reach) |
| ticker | one zsh child per prompt, sleeping in `zselect`; panic is busiest (5 redraws/s) until the deadline |

## 5. Removed
zsh only: T29's printed redraw (`status --brief` in the real-command branch, `__goblin_shown` seeding) and T31's
first-prompt-only greeting (`__goblin_linit`, `__goblin_lstart`, the `still` stop, `--live` / `_live_output`).
Kept: T29 `--mood-line`, `--wake`; T31 ticker, handler, completion skip, stop on PROMPT change. bash: unchanged.

## 6. Tests (T32a)

Unit: `--frames` format (six moods, durations, wrapping, pad on rows 4-5, empty when it cannot draw); `prompt --head`
lines 4-6 and unchanged output without it; `test_hotpath.py` green. pty (real zsh, stub learns `--frames` and
`--head`, vtscreen with a scrollback list): the 14 prototype cases plus Ctrl-C (with and without a user INT trap),
resize, tall buffer, sleepy time (z frame, no ticker), Tab list and menu select, Ctrl-R, a two-line PROMPT with
RPROMPT, `set -u`/`set -e` rc, re-load and `exec zsh` (one ticker), p10k/starship stand-ins (off), a theme precmd
added after ours (off after one prompt), key off (no `--frames`, no ticker, output as today), badge in RPROMPT
only while the goblin shows; after each case no ticker 1 s after exit and the cursor visible. bash byte for byte.

## 7. Rejected

| Alternative | Why not |
|---|---|
| a renderer process per prompt (`status --live` each time) | +36 ms on every prompt |
| render frames inside `goblin prompt` | needs `sprites`/`animate`/config on the hot path and the width |
| cache per mood, render lazily on change | same total, more hook code; all six cost one process (0.4 ms of rendering) |
| install the goblin in `line-init` only | the prompt is drawn twice each time and jumps 8 rows |
| wrap `send-break` for Ctrl-C | zle does not call it on Ctrl-C (prototype) |
| background writer, pinned area | T31 §5 and T30 (corrupt typing, lost scrollback) |

**Risks.** Terminal reflow on resize with a 9-line prompt (owner checks); `prompt_subst` prompts rerun each frame; our
`TRAPINT` is visible to users who inspect traps; zsh runs the trap after precmd (covered by the `line-init` net,
pinned by a test); a theme not on the list that rewrites PROMPT later is caught only after its first prompt.

## Owner decisions (each with a recommendation)

**Taken 2026-12-21 as recommended** (all three), after the owner's firm choice of the always-there goblin; the owner can change them at the T32b look.
1. **Key:** in zsh, `redraw = true` now means the moving goblin above every prompt; `greet = true` keeps the wake
   (and the still greeting where no goblin can show). *Recommended* (no config change; default stays off).
   Alternative: a new key `above = true`, `redraw` keeps printing pictures.
2. **Exit badge `[n]`:** stays alone in RPROMPT while the goblin shows, gone on finished lines. *Recommended.*
   Alternatives: after the counters text beside the goblin; hidden.
3. **Sleepy time:** switch to the still "z" face and stop the ticker. *Recommended.* Alternative: keep moving to a
   fixed cap (e.g. 60 min).

## Decision after the final review: the simpler version (owner)

The review of fix round 3 showed that Ctrl-C at a moving goblin can end the whole interactive shell (a zsh segmentation
fault, or an exit with status 1) when our `TRAPINT` removes the `zle -F` handler from inside the trap. So:

- **No signal trap of ours.** `TRAPINT`, its states and the search flag are gone. Nothing of ours runs from a trap on Ctrl-C.
  After Ctrl-C the old goblin stays above the aborted line, still; the next precmd stops the old ticker and the next prompt
  gets a new moving goblin. Enter is unchanged (transient prompt by `zle-line-finish`, `accept-line` and `send-break`).
- A shell that loaded the older hook and re-sources the new one gets our old `TRAPINT` removed (recognised by its body),
  never a user's own.
- `accept-line` and `send-break` are wrapped once, at the first prompt after a load (not at every prompt), and a widget that
  already leads back to ours is neither saved nor wrapped. A plugin that wraps again at each prompt now sits on top of
  ours; the user's own widget runs on every Enter.
- Test and proof: `_tools/ctrlc_stress.py` presses Ctrl-C at random moments at a moving goblin and counts presses, lost
  keys and shell deaths (numbers in `02_build/output/T32a.md`). Rule from the owner: if the new code ever kills a shell, the
  feature is dropped.

## Decision after the review of the simpler version (last fix)

- **No `zle -F`, fd close or other change of zle's watch list from a signal trap.** `TRAPALRM` (the sleepy "z" face) only kills
  the ticker process and swaps the frames; the tick handler sees the end of the pipe and removes itself in the normal flow.
  `zshexit` only kills the ticker pid.
- **The tick handler is safe to abort and cannot spin:** the handler is removed before our variables are cleared, a handler called
  for an fd that is not our current ticker removes itself, and the handler ignores SIGINT for its own length
  (`trap '' INT` with `localtraps`), because a Ctrl-C that cut a handler short left zle's own state broken (the goblin stood still
  for good, only `exec zsh` repaired it). The price is a Ctrl-C ignored in those few milliseconds (about 1 in 200 at real speeds).
- Known and documented, not fixed: a stale plugin copy of our wrapper after a `source` can stop us wrapping again.
- Rule from the owner stays: a shell death on the new code, forced signal or not, drops the feature. Counted evidence is in
  `02_build/output/T32a.md` ("Last fix").

## Decision T33: Ctrl-C wipes the old goblin (owner)

The owner disliked the still goblin above a cancelled line. `__goblin_lwipe`, the first precmd hook, deletes the old goblin's 8
rows with cursor codes (up `rows + 8`, delete 8 lines, down `rows`; `rows` = prompt and buffer rows as last drawn, recorded in
`line-pre-redraw` only when no input waits). It is a plain print in the normal flow: no signal trap, no zle call, no `zle -F`.
It does nothing after Enter or Ctrl-G (the transient already removed the goblin), after a resize, without a tty, or when the user
has a `precmd` function or a `TRAPINT` (what they print first could move the cursor). Known and accepted: a Ctrl-C that hits while
zle is drawing a line longer than one row (about 1 in 60 such cancels at 0.4 s frames) can leave a blank row or a few goblin rows.
`precmd_functions` is reordered inside a function with `emulate`, so that `ksharrays` at load time cannot cut the array.
