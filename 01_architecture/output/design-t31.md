# prompt-goblin: design T31 (the greeting goblin moves until the first command)

Inputs: owner's wish 2026-12-21 ("every time a terminal opens, the goblin moves"; `greet` and `redraw` are on),
`design-t27.md` (frames, loops), `design-t28.md` (greeting guard), `design-t29.md` (wake, redraw), `design-t30.md`
(dropped), `animate.py`, `sprites.py`, `cli.py` (`cmd_status`), `hooks/zsh.sh`, `tests/shellpty.py`.

**Goal.** In zsh with `greet = true`, a new terminal shows the T27 moves (ok blinks after the wake) above the first
prompt, while the user can already type, complete and edit. At the first command it freezes as the still picture.
**Non-goals.** bash (keeps the still greeting); moving pictures above later prompts or for `redraw`; following
mood changes from other terminals while it moves; new art; any change with `greet = false`.

## 1. Prototype findings (zsh 5.9 in a pty, TERM=xterm-256color, a small VT screen model; throwaway)

- **The proposed background writer fails.** A separate process drawing with save/restore cursor (`ESC7`/`ESC8`)
  while zle echoes keys: 5 of 5 fast-typing runs ended with letters missing from the command line and stray letters
  in the goblin block. Pty writes are not atomic against zle's writes, so the risk exists at any frame rate; it is
  only rarer at the real rate. It also needs the block's row (prompt height, rc output, scrolling), which a
  background process cannot learn without reading the terminal. Rejected (§5).
- **What holds: zle draws the goblin as part of the first prompt.** The frame's 8 rows are put in front of
  `PROMPT`; a ticker wakes zle through `zle -F` (fd watcher) and the handler swaps the frame and runs
  `zle reset-prompt`. Only zle writes to the terminal, so nothing interleaves and zle always knows where the block is.
  Passed in the pty: idle blinking; fast typing (60 keys, 13 ms apart, line intact); a line that wraps; Tab listing;
  Ctrl-R search; Ctrl-L (goblin redrawn at the top with the prompt); empty Enter; Ctrl-C; a start at the bottom of a
  full screen; a two-line `PROMPT` with an `RPROMPT`; the ticker ends by itself at its deadline and leaves the still
  frame; no process left after stop or shell exit; the cursor is never left hidden (zle owns it).
- **One glitch:** with `zstyle ':completion:*' menu select`, a frame during menu selection erased part of the
  listing. Rule: skip frames while the last widget was a completion widget (§2.4).
- zsh does not set `$!` for a process substitution, so the ticker prints its own pid first.
- Cost: one redraw of ~1.7 KB per frame change; ok changes twice per 3 s. No forks per tick (`zselect`).
- **Only the owner can check:** macOS Terminal reflow on resize with a 9-line prompt, restored windows after a
  restart, the look of the blink inside the prompt, and that typing feels normal.

## 2. Mechanism

1. **Renderer: `goblin status --brief --wake --live --cols=N --lines=N`** (one process at init, in `$(...)`; it never
   touches the terminal). Wakes as T29. If it can animate, prints: line 1 `pglive <width> <d1> <d2>...` (each loop step of
   `animate.MOVES[mood]` in hundredths of a second, ticks x 20); then 8 lines per step, the block of `animate._block`
   without the final newline, every escape wrapped in `%{...%}` and `%` doubled, so zle counts widths right.
   Otherwise prints nothing. Animates only if: `sprites.color_level(env)` > 0 and config `color` true, the
   half block encodes, `SIZE + GAP + text <= cols`, and `lines >= 14` (block, prompt, room for a list).
   `animate.py` gets one pure helper `steps(mood, level, head)` -> list of (hundredths, 8 rows); `frame` reused.
2. **Greeting statement (zsh, init, same T28 guard):** if `zmodload zsh/zselect` works and `promptpercent` is on,
   `__goblin_live=$(command goblin status --brief --wake --live --cols=$COLUMNS --lines=$LINES </dev/null 2>/dev/null)`;
   if that is empty, `command goblin status --brief` prints the still greeting as today (a second process only in
   the fallback; no second wake). Nothing is printed at init when it will move.
3. **Start, in the first-prompt branch of `__goblin_precmd`** (after the T29 seed), if `__goblin_live` is set:
   keep `__goblin_lbase=$PROMPT`; set `PROMPT=<step 1>$'\n'$__goblin_lbase`, remember it in `__goblin_lset`;
   open the ticker `exec {__goblin_lfd}< <(...)`, read its pid line, `zle -F -w $__goblin_lfd __goblin_ltick`;
   remember `$COLUMNS:$LINES`. All plain `typeset -g` variables, never exported, never on disk.
   **Ticker** (zsh subshell): prints its pid, then loops: `zselect -t <d_k>`, `print <next k> || exit`; ends after
   the deadline = `__GOBLIN_IDLE_S` (the sleepy time, default 10 min) or 600 s when idle is off.
4. **`__goblin_ltick` (zle widget, fd handler):** read a line; EOF -> stop(still). If `PROMPT != __goblin_lset`
   (a theme or the user changed it) -> stop(leave). If `$COLUMNS:$LINES` changed -> stop(still if the block still
   fits `COLUMNS`, else base). If `$LASTWIDGET` is a completion or menu widget -> skip this frame. Else set the
   frame, update `__goblin_lset`, `zle reset-prompt`.
5. **`__goblin_lstop <still|base|leave>`:** if the fd is open: `zle -F` remove, `kill` the pid, close the fd; set
   `PROMPT` (still = step 1 + base, base = `__goblin_lbase`); `zle reset-prompt` only when zle is active.
   Called from: zle `line-finish` (added with `add-zle-hook-widget`, still: Enter, also empty Enter), `preexec`
   (then `PROMPT=$__goblin_lbase` if it still equals our value), the precmd's no-command branch (Ctrl-C at the
   prompt, base), `zshexit`, and at the top of the hook on a re-load. `exec zsh` and `source ~/.zshrc` are commands,
   so `preexec` has stopped everything before they run.

## 3. Process lifetime: one ticker per new terminal, at most until its deadline

| Stop | How it ends | Picture left |
|---|---|---|
| Enter with a command, empty Enter | line-finish: kill + close | still frame above the line |
| Ctrl-C at the prompt | precmd: kill + close | last frame (eyes may be shut) |
| resize | next tick: kill + close | still, or no picture if too narrow |
| deadline reached | ticker exits, handler sees EOF | still frame |
| shell exits, window closed | zshexit kill; else write to a closed pipe kills it (<= one step, 2.8 s) | n/a |
| PROMPT changed by others | kill + close, PROMPT untouched | whatever zle draws |

Redraw (T29): unchanged. The first prompt seeds `__goblin_shown` with the woken `ok`, so the first command draws
no second picture unless the mood changes. `TRAPALRM` may still run `zle reset-prompt`; it keeps the current frame.

## 4. Tests (T31a)

- Unit: `--live` output format and durations per mood; `%{ %}` wrapping and `%%`; empty output when piped env has
  `NO_COLOR`, `color = false`, `--cols` too small, `--lines` < 14; `--wake` as T29; `prompt` hot path unchanged.
- pty, real zsh with the stub (stub `--live` prints two frames marked `FRAME-A`/`FRAME-B`, durations from
  `STUB_LIVE_D`, e.g. 5 5) and a new `tests/vtscreen.py` (VT model: CUP, CUU/CUD/CUF/CUB, EL, ED, ICH/DCH/ECH,
  DECSC/DECRC, scrolling, cursor show/hide). Wait for screen text, never fixed sleeps. Cases: frames alternate
  while idle; typing 60 keys fast then Enter runs exactly the typed command and the line on screen is intact; Tab
  list; menu select (listing stays); Ctrl-R; Ctrl-L; Ctrl-C; empty Enter; resize; start at the bottom of a full
  screen; two-line PROMPT plus RPROMPT; `set -u`/`set -e` in the rc; `exec zsh` and `source` rc start no second
  ticker; deadline ends with the still frame; after every case the ticker pid is gone within 1 s and the cursor is
  visible; `-t 1` false, `greet` off, old stub without `--live` -> still greeting as T28; bash byte for byte as T29.

## 5. Rejected

| Alternative | Why not |
|---|---|
| Background writer with save/restore cursor (the first proposal) | interleaves with zle echo (5/5 runs corrupted the command line); block row unknowable; must guess on Ctrl-L, lists, wraps |
| Pinned top area (T30) | dropped: Terminal lost scrollback, `less` scrambled |
| Blocking timed play before the first prompt (e.g. 3 s of `--animate`) | delays every new terminal, keys typed meanwhile only echo below it; owner wants it to keep moving |
| Freeze at the first key | simpler, but the owner asked to type while it moves; kept as decision 1's alternative |
| Python ticker process | ~10 MB for minutes; a zsh subshell with `zselect` does it without forks |
| `sched` as the timer | whole seconds only, a blink is 0.2 s |

## 6. Risks

- Resize in Terminal re-wraps the 9-line prompt; zle may leave a strip of an old frame above (T31b checks).
- Prompts with `prompt_subst` and `$(...)` (starship, git helpers) rerun at each frame change; capped by the deadline.
- A theme that rewrites `PROMPT` in its own later precmd hides the goblin completely in that case (no greeting).
- Accessibility: motion stays opt-in (`greet`); `NO_COLOR` gives the still text greeting.

## Owner decisions

**Taken 2026-12-21 as recommended** (all three): the owner asked for the moving goblin without further questions ("Do it"); the owner can change them at the T31b look.

1. **Keep moving while typing**, until Enter. *Recommended.* Alternative: freeze at the first key.
2. **Lifetime = the sleepy time** (`idle_minutes`, default 10), then the still frame. *Recommended.*
   Alternative: a fixed 60 s.
3. **No new config key**: in zsh, `greet = true` now moves. *Recommended.* Alternative: `greet_moves = false`
   to keep it still.
