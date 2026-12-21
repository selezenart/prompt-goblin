# prompt-goblin: design T29 (redraw on mood change, fresh mood on start, whole-cell "z")

Inputs: owner's wishes 2026-12-20, `design-t28.md`, `design-t26.md` §4, SOW §5 (moods, decay, idle, "one
goblin"), `mood.py`, `state.py`, `cli.py` (`cmd_prompt`, `cmd_init`, `cmd_status`, `_force_and_save`),
`sprites.py`, `animate.py`, both hooks, `tests/stub_goblin.sh`, `tests/test_hotpath.py`.

**Goal.** (1) The still pixel goblin with its two lines (`goblin status --brief`) shows above the next prompt
when the goblin's mood differs from the one last shown in that terminal. (2) A new terminal wakes the goblin
with a fresh mood (`ok`); counters stay. (3) The sleepy "z" in the terminal sprite uses whole cells only.

**Non-goals.** A picture above every prompt; a picture for display-only faces (snort, idle sleepy, glance,
the `[n]` badge); animation; changes to the decay or idle rules in `mood.py`; anything on by default.

## 1. Pieces

1. **`goblin prompt --mood-line`** (new bool flag, `_BOOL_FLAGS`): prints a third line, the stored mood
   (`r.mood`, one of the six mood names) after the two existing lines. Without the flag the output is byte
   for byte unchanged, so the two-line contract (tests, `GOBLIN_SEGMENT_PLAIN` for starship/p10k, an old
   hook still loaded in an open shell after `pipx upgrade`) is untouched. Cost: one string join.
2. **Config key `redraw`** (bool, default `false`) in `state.DEFAULT_CONFIG`. `goblin init` bakes a fourth
   header line `__GOBLIN_REDRAW=1` or `__GOBLIN_REDRAW=` after `__GOBLIN_GREET=`.
3. **Hooks** (zsh and bash, same logic; `${var-}` everywhere for `set -u`, `|| :` for `set -e`):
   - With `__GOBLIN_REDRAW` set, both `goblin prompt` calls in `precmd` add `--mood-line`; `__goblin_set`
     splits a third line into `__goblin_mood` (plain stays the middle line; two-line output leaves
     `__goblin_mood` empty). `TRAPALRM` never passes the flag and never draws.
   - First prompt (the `--no-cmd` branch): `__goblin_shown=$__goblin_mood`, no picture. This seeds the
     value after the greeting, after `source ~/.zshrc` (zsh re-load resets the variables) and after
     `exec zsh`, so none of them print.
   - Real-command branch, after `__goblin_set`: if `__goblin_mood` is non-empty and differs from
     `__goblin_shown`, set `__goblin_shown` first, then, if `-t 1`,
     `command goblin status --brief </dev/null 2>/dev/null || :`. Empty Enter runs nothing (as today).
   - "Last shown" is a plain shell variable, one per terminal, never exported and never on disk: each
     terminal has its own scrollback; tmux panes and nested shells start their own value.
4. **Wake on a new terminal: `goblin status --brief --wake`.** The T28 greeting statement (same guard by
   `GOBLIN_GREETED_TTY`) passes `--wake`. Before printing, if the stored mood is not `ok` or its age is not
   0, it calls `_force_and_save("ok", 0)` (counters kept, `pets` +0, a `mood` event when the mood changes
   and `events` is on). If already `ok`/0 it writes nothing. Same single process as the greeting today.
5. **Sprite.** `sprites.TERMINAL_FACES = {"sleepy": <face with the z as (13,0,2,2) and (14,2,2,2)>}`; `_grid`
   uses it when no `face` is passed. `sprites.FACES` stays equal to the demo's `sprites.js` (test kept).
   Measured: today's z has three half-block cells (x13 and x14-15 in rows 0-3), which is where the thin
   lines are. The new z is two whole-cell steps (top-left pair, lower-right pair): no half block, a slightly
   blockier "z". Rows 0-3 at x13-15 hold nothing else, so the head and ears are untouched. `animate.LIDS`
   (no z) is unaffected.

## 2. What "fresh" means and why at greeting time

Today nothing resets a stored mood over time: decay counts only prompts after real commands, and idle only
changes the *display* (sleepy, then snort); a `sad (age 2)` survives a night. So no existing rule covers it.

- **Fresh = `ok`, age 0**, applied when a new terminal greets (new window, tab, tmux pane, IDE terminal,
  windows restored after a restart). Not on `source ~/.zshrc`, `exec zsh` or nested shells (T28 guard).
- **Tied to `greet`.** Without `greet` there is no start-up process, and adding one for everyone would
  cost ~35 ms per new terminal and surprise upgraders.
- **Other open terminals:** state is one shared goblin (SOW "One goblin"). After a wake they show `ok` on
  their next real command, and with `redraw` on they draw the `ok` goblin once. That matches "the goblin
  woke up". The mood engine and its rules stay unchanged; wake is the same kind of forced mood as `pet`.

## 3. Cost (measured here, macOS, pty, 15 runs; this harness is slower than T28's)

`goblin prompt` 62 ms median, `goblin status --brief` 79 ms (T28 measured 21 ms and 36 ms). So:
redraw off: no extra process, identical prompt output, one `[[ ]]` test per prompt. Redraw on, mood
unchanged: one string compare. Mood changed: one extra `status --brief` process, about 35 ms on that prompt
only. A failed command then three good ones gives two pictures (sad, then ok): 16 lines of scrollback.
Wake: no extra process (it is the greeting's process) and one state write only when the mood was not fresh.

## 4. Behaviour notes

- Never more than one picture per prompt: the only drawing statement is in the real-command branch; the
  greeting is init-time, before the first prompt, which never draws.
- Badge and glance: the prompt segment still shows them; the picture shows the stored mood with its lines.
- Narrow window / `NO_COLOR` / no 256 colours: `status --brief`'s own fallback (two text lines).
- tmux: `fit` measures the pane; `TERM=screen*` without `TMUX` gets the text lines (T26 rule).
- A race with another terminal between `prompt` and `status` can draw the newer mood; `__goblin_shown`
  then holds the older name and the next prompt may draw once more. Harmless, rare.

## 5. Tests (deterministic)

- Unit: `prompt --mood-line` prints three lines with `r.mood`, two lines without (existing tests unchanged);
  `status --brief --wake` turns `sad`/2 into `ok`/0, keeps counters, writes one `mood` event, and with
  `ok`/0 leaves `state.json` untouched (mtime and bytes); `init` header has `__GOBLIN_REDRAW=` / `=1`.
- Sprites: sleepy grid has no half block anywhere in rows 0-3, x13-15; FACES still equal `sprites.js`.
- pty, zsh and bash (`tests/shellpty.py`, real binary, temp XDG dirs): with `redraw = true`: `false` draws
  once; `false` again draws nothing; three `true` draw `ok` once; empty Enter, `source` rc, `exec`, nested
  shell draw nothing; `goblin pet` draws love; with `greet` and a stored `sad`, a new pty greets `ok`.
  With `redraw` off the stub log shows no `--mood-line` and no `status` call. zsh with a 1-second idle:
  `TRAPALRM` draws no picture. Run with `set -u` and `set -e` in the rc file. Each picture counted by its
  `mood ` line between two prompts. `test_hotpath.py` unchanged and green.
- The stub goblin learns `--mood-line` (prints `${STUB_MOOD:-ok}` as the third line).

## 6. Rejected

- **Infer the mood from the plain face**: display differs from mood (snort, sleepy, glance, badge).
- **Render the picture inside `goblin prompt`** (saves ~35 ms on change prompts): it runs in `$(...)` and
  cannot see the width, needs `config`/`sprites` on the hot path and a new output contract.
- **"Last shown" in a file or exported variable**: a file costs a read per prompt and is shared wrongly;
  an export is copied into tmux panes and child shells.
- **Time-based wake rule in `mood.py`** (mood resets after `idle_minutes` away): changes behaviour for every
  user and misses "a new tab right after a failure"; the owner asked for "each start".
- **Wake inside `goblin init`**: runs in `$(...)` on every re-load and nested shell, and with `greet` off.

## 7. Owner's change

Add `redraw = true` to `~/.config/prompt-goblin/config.toml` (`greet = true` is already there). New terminal.

## 8. Owner decisions

**Approved 2026-12-20: all five as recommended.**

1. Redraw has its own key `redraw` (default off). **Recommended.** (Alternative: follow `greet`.)
2. Fresh = `ok` at a new terminal's greeting, only with `greet = true`, shared by all terminals.
   **Recommended.** (Alternatives: `happy` when away 8 h or more; a time rule in the mood engine.)
3. Redraw draws with a second process only on prompts where the mood changed (~35 ms there).
   **Recommended.** (Alternative: render inside `goblin prompt`.)
4. Redraw follows the stored mood, not display-only faces (snort, idle sleepy, glance, badge).
   **Recommended.**
5. Sleepy "z": two whole-cell steps in the terminal sprite only, judged in T29b. **Recommended.**
   (Alternatives: no z in the terminal; keep the thin lines.)
