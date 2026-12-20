# prompt-goblin: design T28 (the goblin greets a new terminal)

Inputs: owner's wish 2026-12-20, `design-t26.md`, `design-t27.md`, `cli.py` (`cmd_init`, `cmd_status`,
`_status_head`, `_status_lines`), `sprites.py`, `config.py`, `state.py`, both hooks, README. Builds on round 17
(`--animate`, not merged yet). Timings measured here (macOS, Python 3.14, in a pty, 15 runs each).

**Goal.** When a new terminal opens, the still pixel goblin with the `mood` and `counters` lines (as in
`goblin status`) shows once above the first prompt.

**Non-goals.** Anything above later prompts; animation; new art; events or paths in the greeting; changes to
`goblin prompt`, `goblin record`, `precmd`/`preexec`, the state file or the event log; a greeting by default.

## 1. Pieces

1. **`goblin status --brief`**: the first two lines of `goblin status` only (`_status_head(mood, _status_lines(st))`),
   no events list, no paths. Same fallbacks as `goblin status`: pixel goblin in a colour terminal that is wide
   enough, else the text face on the mood line, plain lines without a face when piped. Read-only: it reads the
   state and config files and writes nothing. With `--animate` it plays, then prints the brief block.
2. **Config key `greet`** (bool, default `false`) in `state.DEFAULT_CONFIG`; `_valid_config_value` already
   accepts any bool key. Old `config.cache.json` files lack the key and are recompiled once (existing rule).
3. **`goblin init` bakes it**: a third header line `__GOBLIN_GREET=1` or `__GOBLIN_GREET=` after the two
   existing lines (tests pin only those, so they stay green). `cmd_init` already loads the config for
   `idle_minutes`, so this costs nothing.
4. **The hooks print it once**, as the last statement inside their existing `if` body (init time, never
   in `precmd`):
   - zsh: `if [[ -n $__GOBLIN_GREET && -t 1 && -n $TTY && ${GOBLIN_GREETED_TTY-} != "$TTY" ]]; then export GOBLIN_GREETED_TTY=$TTY; command goblin status --brief </dev/null 2>/dev/null; fi`
   - bash: the same with `$__goblin_tty` (already looked up once at load) instead of `$TTY`.

## 2. Why print only when the exported terminal name differs

| Case | Result | Why |
|---|---|---|
| new window or tab, tmux new pane, VS Code / IDE terminal | greets | new pty, so `$TTY` differs from any inherited value |
| `source ~/.zshrc` again, `exec zsh`, `zsh` or `bash` inside a shell | silent | same terminal; the variable is set (bash also skips re-loads with `__goblin_loaded`) |
| `ssh host` with a pty | greets if that host has goblin with `greet = true` | ssh does not forward the variable; new pty there |
| `ssh host cmd`, scripts, `zsh -c`, cron | silent | not interactive (the hook's own guard) |
| output not a terminal | silent | `-t 1` |

Rejected guards: a plain shell variable (lost on `exec zsh` and in nested shells, so it prints again); an
exported flag without the terminal name (tmux copies the starting environment into every new pane, and
VS Code inherits it, so they would never greet).

## 3. Key decisions

- **Off by default, behind a config key.** Rejected: on by default (upgrading users suddenly get 8 extra
  lines in every new terminal, and powerlevel10k's instant prompt warns about output during start-up).
  Rejected: an env variable like `GOBLIN_PLACEMENT` (a config key matches `color`, `garden_glance`, and the
  `.zshrc` line stays the one from the README).
- **The hook prints, not a line the user adds.** Rejected: README tells users to add
  `goblin status --brief` to `.zshrc` (it prints again on every `source ~/.zshrc`, `exec zsh` and nested
  shell unless each user writes the guard above themselves, for zsh and bash).
- **At init time, not in the first `precmd`.** `precmd` is the hook's hot path and resets on re-load; an init-time
  statement keeps both hooks' prompt functions byte for byte unchanged.
- **No pre-rendered picture in the `init` output.** That would save one process start, but `init` runs in
  `$(...)` and cannot see the window width, and people who cache `init` output would freeze the mood.
- **Narrow or no colour: the text face, as `goblin status` does** (two short lines). One rule for both
  commands; the README sentence about fallbacks stays true. (Owner decision 3.)

## 4. Cost

`python -c pass` 19 ms; `goblin status` 36 ms median (48 max); `goblin prompt` 21 ms. `--brief` skips
the events read, so expect about 35 ms, once per new terminal, and only with `greet = true`. With
`greet` off: no extra process, one extra assignment in the eval'ed text.

## 5. README (exact changes)

Commands table, after the `goblin status --animate` row:
`| goblin status --brief | only the pixel goblin with the mood and counters lines |` (command in backticks).

Configuration block, after `color = true`:
`    greet = false            # true: the goblin and its two lines once above the first prompt of a new terminal`

New paragraph at the end of "Turn it on":
> To see the goblin once when a terminal opens, set `greet = true` in the config file (see Configuration).
> It shows in each new window, tab, tmux pane or IDE terminal, never again in the same terminal (not after
> `source ~/.zshrc`, `exec zsh` or a nested shell) and never above later prompts. It costs about 35 ms at
> start-up. With powerlevel10k's instant prompt, leave it off: p10k warns about output during start-up.

## 6. The owner's change

No change to `~/.zshrc`. Add one line to `~/.config/prompt-goblin/config.toml` (create it if missing):
`greet = true`. Open a new terminal.

## 7. Risks

- A new terminal whose pty number equals one inherited in `GOBLIN_GREETED_TTY` (e.g. tmux server started
  from a tab since closed) stays silent. Rare, harmless.
- VS Code may draw the first output before its final resize; the fit check uses the width at that moment.
  Checked by the owner in T28b.
- Ctrl-C during the 35 ms: Python exits quietly (existing `main` behaviour); the rc file goes on.

## 8. Owner decisions

**Approved 2026-12-20: all four as recommended.**

1. Off by default, turned on with `greet = true` in the config file. **Recommended.** (Alternative: on by default.)
2. The hook prints it (no line for users to add); guard by terminal name as in section 2. **Recommended.**
3. Narrow window or no colour: the text-face lines, as `goblin status`. **Recommended.** (Alternative: print
   nothing in the greeting.)
4. Name the flag `--brief` and the key `greet`. **Recommended.**
