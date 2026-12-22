# design T34: start the goblin by hand (`autostart = false`, `goblin start`, `goblin stop`)

Decided by the owner; small by intent.

- **Config:** `autostart`, boolean, default `true` (nothing changes for others). Handled like the other boolean keys
  (`DEFAULT_CONFIG`, validation, config cache).
- **`goblin init zsh|bash`:** with `autostart = false` it prints only the shell function `goblin`. `goblin init <shell> --start`
  ignores the key and prints the full hook plus the function. The function is part of the output with `autostart = true` too.
- **The function** `goblin`: `start` (one argument) evals `command goblin init <shell> --start` and says so (one line; "already on"
  if `__goblin_unload` exists; not `GOBLIN_HOOK`, which nested shells inherit); `stop` calls `__goblin_unload` if the hook is loaded (one line; "already off" otherwise); anything
  else is `command goblin "$@"` with its status. It is defined inside `eval '...'` after `unalias goblin`, so that an alias cannot
  stop the definition from parsing (the alias is removed, it would shadow the function anyway). No `emulate -L zsh`: its LOCAL_TRAPS drops our
  TRAPALRM on return, and TMOUT without it logs the shell out. `precmd` also removes our TMOUT if the trap is missing. The hooks' own `command goblin` and `command -v goblin` are unchanged.
- **zsh `__goblin_unload`** (normal flow, never from a trap): `__goblin_lstop none` (handler, ticker, fd), `lrestore` and `rstrip`
  (PROMPT and RPROMPT the user's own, edits included), `add-zsh-hook -d` for precmd (two), preexec, zshexit,
  `add-zle-hook-widget -d` for the three zle hooks, `accept-line`/`send-break` restored from the saved widget or the builtin; if a
  plugin sits on top and leads back to ours, a plain pass-through function stays; if nothing leads back to ours, everything goes.
  `TMOUT` and `TRAPALRM` removed only while still ours; `GOBLIN_*` exports unset (never the user's `GOBLIN_PLACEMENT`); all
  `__goblin_*` functions and `__goblin_*`/`__GOBLIN_*` parameters unset.
- **bash `__goblin_unload`:** our functions out of `preexec_functions`/`precmd_functions`, PS1 stripped of our segment,
  `__bp_interactive_mode` put back, all of ours unset. `bash-preexec` stays loaded (it cannot be unloaded cleanly).
- **The program alone:** `goblin start|stop` prints a one-line hint on stderr and exits 1; both are in `--help`. `goblin doctor`
  reports hook, hook-shell and tmout as `ok ... off, run goblin start` when `autostart = false` and the goblin is not started.
- **Hot path:** `goblin prompt` is untouched (no new imports).
- **Bent:** an alias `goblin` is removed (not kept); `GOBLIN_GREETED_TTY` is unset by stop, so a later start greets again if `greet` is on.
