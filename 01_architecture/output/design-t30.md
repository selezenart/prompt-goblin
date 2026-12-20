> **Dropped 2026-12-21.** The owner ran two checks in macOS Terminal: with a scroll region that does not
> start at row 1, all 100 scrolled lines were lost from scrollback, and `less` showed its lines scrambled.
> Both are deal-breakers (section 1, decision 2); a bottom area would keep the `less` problem. Replaced by T31
> (the greeting goblin moves until the first command).

# prompt-goblin: design T30 (pinned goblin area at the top, experiment)

Inputs: owner's wish 2026-12-20, `design-t29.md`, `design-t28.md`, `design-t27.md` §4, `design-t26.md` §4,
`cli.py` (`cmd_status`, `cmd_prompt`, `cmd_init`), `sprites.py`, both hooks, `tests/shellpty.py`, `tests/test_t29_redraw.py`.

**Goal.** With `redraw = "pinned"`, the top rows of the window hold the pixel goblin and its two lines; the shell
scrolls below; on a mood change the goblin is replaced in place. **Non-goals.** Repainting while a program runs
or while the prompt waits (resize, idle); bash; animation; any change for `redraw = false` or `true`.

## 1. Findings (pty experiments in a scratch folder, GNU screen 4.0 as the emulator, byte captures of real tools)

- **DECSTBM** (`ESC[top;bottom r`) works for this: a zsh prototype kept a 4-row area fixed while `seq 30`
  scrolled below it, and a Ctrl-L widget cleared only the shell part (§3). The sequence **moves the cursor to
  the top-left**, so it is always wrapped in save/restore.
- **Save/restore: `ESC 7` / `ESC 8`** (DECSC/DECRC), not `CSI s` / `CSI u`: every target (Terminal, iTerm2,
  tmux, screen) has them, they are xterm's terminfo `sc`/`rc`, and `CSI s` clashes with xterm's left/right margin mode.
- **Scrollback (the big unknown).** Lines that scroll out of a region whose top is not row 1 are dropped from
  scrollback by xterm and tmux (they keep history only for a region that starts at row 1). GNU screen kept
  them. iTerm2 has a profile option for this ("save lines to scrollback when an app status bar is present").
  **macOS Terminal could not be driven from here**: T30b checks it first. If it drops them, every long
  output above the visible window is lost: a deal-breaker for daily use (decision 2).
- **What real tools send** (captured in a pty, `TERM=xterm-256color`): `clear` = `ESC[H ESC[2J ESC[3J` (keeps
  the region, homes the cursor into the area); `reset` = `ESC c` (full reset: region gone); `vim` sets
  `ESC[1;24r` itself and leaves it full screen; `less` switches to the alternate screen and never sets a region,
  so if the terminal keeps our region on the alternate screen, the top rows of `less`/`man`/`git log` stop
  scrolling while it runs (unknown for Terminal; iTerm2 keeps a region per screen). On return the main screen
  comes back intact; only the region may be gone.
- **Resize:** xterm resets the region on resize; Terminal/iTerm2 may also reflow lines. Only the next prompt fixes it.

## 2. Mechanism

- **Config:** `redraw` takes `false`, `true` or `"pinned"` (`config._valid` gets a special case; any other
  string = invalid = default `false`). `goblin init` bakes `__GOBLIN_REDRAW=pinned`. One key, because "below"
  and "pinned" exclude each other. **zsh only** for now: the bash hook already treats any non-empty value as
  on, so bash with `"pinned"` simply behaves like `true` (macOS bash 3.2 does not keep `LINES` current).
- **Renderer: `goblin status --pinned [--wake] --cols=N`** (one process, run in `$(...)`). It never touches the
  terminal: colour from the environment (`sprites.color_level`), width from `--cols`. Output: line 1 = `H`
  (area height), line 2 = the area as one line of escapes: for each row i in 1..H `ESC[i;1H` + row + `ESC[K`,
  last row blank, ending with an SGR reset. Sprite fits: `H = 9` (8 sprite rows with the two lines beside rows
  4-5, one blank). No colour, `NO_COLOR`, `TERM=screen*` outside tmux, or too narrow (T26 rule): the two text
  lines, `H = 3`. ~1 KB.
- **Shell state (zsh, plain variables, never on disk):** `__goblin_pic` (the escapes), `__goblin_ph` (H),
  `__goblin_geo` (`$LINES:$COLUMNS` at render), `__goblin_on` (area active). Exported `GOBLIN_PINNED_TTY=$TTY`
  says "this terminal already has an area" (same idea as `GOBLIN_GREETED_TTY`).
- **paint** (shell builtin `print`, no process): `ESC7 ESC[?25l` + `__goblin_pic` + `ESC[H+1;LINES r` + `ESC8 ESC[?25h`.
- **room** (first paint in a terminal without an area): `ESC7 ESC[r ESC8` (drop any region), H newlines then
  `ESC[H A` (makes H free rows below the cursor; scrolled lines go to scrollback normally), then
  `ESC7 ESC[1;1H ESC[H L ESC8 ESC[H B` (insert H rows at the top, the old screen moves down, cursor follows).
  Nothing visible is overwritten or lost.

## 3. What the hook does when

| When | Action | Processes |
|---|---|---|
| init (rc file), `-t 1` | render once; with the T28 greeting guard true it adds `--wake` and replaces the greeting picture | 1 (as `greet` today) |
| first prompt | seed `__goblin_shown` (T29); if `GOBLIN_PINNED_TTY != $TTY`: room; paint; export the variable | 0 |
| prompt after a real command | if `$LINES:$COLUMNS` changed or the mood line differs from `__goblin_shown`: re-render; then paint (also self-heals after `vim`, a nested shell's exit, a program that reset the region) | 0, or 1 on change |
| ... and the command word was `clear` or `reset` | after paint, `ESC[H+1;1H` (cursor below the area) | 0 |
| empty Enter, `TRAPALRM` | nothing new | 0 |
| Ctrl-L | if `clear-screen` is still the built-in widget, it is replaced by one that does `zle -I`, then `ESC[H+1;1H ESC[J`: clears the shell part only (prototype passed) | 0 |
| window shorter than `H + 6` rows | `ESC7 ESC[r ESC8`, `__goblin_on=`; no area until a prompt sees it tall enough again | 0 |
| shell exit (`zshexit` hook) | `ESC7 ESC[r ESC8` if the area is on; the parent shell repaints at its next prompt | 0 |

`source ~/.zshrc`, `exec zsh`, nested `zsh`: same TTY, so no room, just paint in place. tmux pane: own TTY,
own area (and no scrollback from it, see §1). Per-prompt cost when nothing changed: one `[[ ]]` and one
`print` of ~1 KB, no process; the change prompts cost one `status --pinned` process (~35 ms, as T29).

## 4. Known gaps (the owner was told; all heal at the next prompt after a real command unless noted)

- A program that clears the screen without the word `clear` (alias `c`, a script, `tput clear`) leaves the
  cursor inside the area; the goblin and the prompt overlap for a few prompts until output pushes the cursor
  below row H. Fixing it needs a cursor-position query per prompt (rejected, §6).
- Resize: lines the terminal reflowed into rows 1..H are overwritten at the next prompt.
- While `less`/`man` run, the top rows may freeze (terminal-dependent, T30b).
- Killed shell (no exit hook): the region stays until `reset` or a new shell in that window.
- Turning it off: new terminals are normal; open ones keep the area until exit or `reset`.

## 5. Tests (deterministic)

- **`tests/vtscreen.py`**, a small screen model fed the pty bytes: printable text with wrap, CR, LF (scrolls
  only inside the region), `CUP`, `CUU/CUD`, `EL`, `ED`, `IL`, `DECSTBM` (homes the cursor), `ESC7/ESC8`, RIS;
  SGR and `?25` ignored; a scrollback list filled only when the region starts at row 1 (xterm rule). Its
  own unit tests cover each sequence.
- **pty, zsh, stub goblin** (stub learns `status --pinned`: `H=4`, rows `STUB 1..3`, mood from `STUB_MOOD`):
  after 50 lines of output rows 1-3 still hold the stub area and the prompt is below row 4; unchanged mood =
  no `status` call in the stub log; mood change = exactly one; empty Enter, `TRAPALRM` = no paint bytes;
  `setwinsize` to fewer rows = one re-render and a region ending at the new last row; 8 rows = `ESC[r`, no
  area; `clear` and Ctrl-L leave the prompt at row 5 with the area intact; first prompt with text already
  on screen keeps that text (moved down); `source` rc, `exec zsh`, nested zsh = no room; exit sends
  `ESC7 ESC[r ESC8`. `set -u`/`set -e` in the rc file. Pexpect screen 24x80.
- **End to end:** real goblin, `TERM=xterm-256color`: `H = 9`, sprite cells in rows 1-8; `NO_COLOR`: `H = 3`.
- **Unchanged:** `redraw = false`/`true` init output and every existing test (incl. `test_t29_redraw.py`,
  `test_hotpath.py`); bash with `"pinned"` behaves exactly like `true`.

## 6. Rejected

- **Ask the terminal for the cursor row (`ESC[6n`) every prompt:** a round trip per prompt (slow over ssh)
  and it eats typed-ahead keys. **Origin mode (DECOM)** to keep the cursor out of the area: shifts every
  full-screen program that addresses absolute rows (vim's top rows would land below the area).
- **Drop the region during commands, re-set it at the prompt:** output scrolls the goblin away, and painting it
  back overwrites up to 9 rows of fresh output that never reached scrollback.
- **Re-render with a process every prompt:** ~35 ms on every prompt; the cached escapes do the same for free.
- **A new key `pinned = true`:** two keys that contradict each other (`redraw = true` + `pinned = true`).
- **SIGWINCH trap:** zsh allows one `TRAPWINCH`, users and themes own it; `$LINES` checked at the prompt is enough.
- **Pinned bottom area** (region from row 1, goblin under the prompt): very likely keeps scrollback everywhere,
  but not what the owner chose. Kept as the fallback in decision 2 (same code, other rows).

## 7. Verdict

It works on the happy path and costs about nothing per prompt, but it fights the terminal: scrollback (possibly
lost in Terminal and tmux), pagers, resize and stray clears are outside the hook's control. **Keep it an opt-in
experiment** (`redraw = "pinned"`, zsh only, not in the default config, README marks it "experimental"). Make it
the recommended mode only if T30b shows Terminal keeps scrollback and `less` scrolls whole.

## 8. Owner decisions

1. One key: `redraw = "pinned"` (false / true / "pinned"). **Recommended.** (Alternative: a new key.)
2. If T30b shows Terminal drops scrollback with a top area: switch to a bottom area, or drop T30.
   **Recommended: try the bottom area once, drop it if that also fails.**
3. zsh only; bash with "pinned" acts like `true`. **Recommended.**
4. Ctrl-L clears only the shell part (when `clear-screen` is not already customised). **Recommended.**
   (Alternative: leave Ctrl-L alone; the area comes back at the next prompt after a real command.)
5. Repaint from the cached picture on every prompt after a real command (~1 KB, no process). **Recommended.**
   (Alternative: repaint only on changes; cheaper, but the area stays wrong after `vim`, nested shells, `reset`.)
6. Leave the T29 "below" mode as it is, selectable with `redraw = true`. **Recommended.**
