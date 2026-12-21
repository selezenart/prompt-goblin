# Review: Round 21, T32a, fix round 1 (the goblin always above the current prompt, gone on Enter, zsh)

Scope: `git diff 7590ffc..3ecf7ee` on `build/round-21`, read together with the first round (`4485c6f..055dbea`), and the "After review" section of `02_build/output/T32a.md`.

How I checked: my first-round probes again plus new ones for the widget wrapping, one at a time, in a scratch copy of `3ecf7ee` (zsh 5.9 in a pty, stub goblin, isolated HOME, ZDOTDIR, XDG_* and USELESS_FRIENDS_EVENTS). The real zsh-autosuggestions 0.7.1 and zsh-syntax-highlighting 0.8.0 were loaded from the scratch folder. The real repo's code and tests were not changed.

**Verdict: CHANGES NEEDED (1 blocker, 3 should-fix, 7 nits).** Both blockers of round 1 are fixed. The new blocker comes from the fix and is a one-word change per caller.

All `zsh.sh` references are to `src/prompt_goblin/hooks/zsh.sh`.

## Round 1 findings: status

| Finding | Status |
|---|---|
| 1 blocker, frozen goblin in an edited PROMPT | fixed: all five probes clean (edit then Enter, vi-mode indicator, `(env)` prefix, appended text, edit while asleep) |
| 2 blocker, wrapped line floods the scrollback | fixed for normal text (0 lines added in 5 s, was 120); wide characters are still undercounted, finding 4 |
| 3 Ctrl-G | fixed in a plain shell; not with zsh-autosuggestions, finding 3 |
| 4 background job | fixed: small face while a job exists, one goblin afterwards |
| 5 failing `zle-line-finish` | fixed for Enter in a plain shell; see finding 3 and nit 5 |
| 6 long completion list | left open, documented |
| 7 Ctrl-C in Ctrl-R | the goblin stays, but the fix breaks later Ctrl-C and Ctrl-G, finding 2 |
| 8 async theme | fixed: off after the first prompt |
| 9, 11, 12 nits | done (README says it, leftover names gone, paragraph split); the run time stays above the 40 s limit |

## Findings

1. **blocker** `zsh.sh:121`, `:144`, `:213` (`__goblin_rows` sets `REPLY`): the hook overwrites the user's `$REPLY` at every prompt, key press and tick.
   - `REPLY` is the default variable of `read` and `select`, and `__goblin_rows` sets the global one.
   - Probe: `read`, type `hello`, then `echo REPLY=$REPLY`. `redraw` off: `REPLY=hello`. `redraw` on: `REPLY=1`. This is wrong data in the user's shell, without any message.
   - Suggestion: `local REPLY` in the three callers (`__goblin_ltick`, `__goblin_lpre`, `__goblin_install`). Tried in the copy: `REPLY=hello`. Add this probe as a test.

2. **should-fix** `zsh.sh:175-176`, `:396`: after Ctrl-C has ended a Ctrl-R search, `__goblin_isr` stays 1, so later Ctrl-C and Ctrl-G leave the old goblin on screen.
   - zsh does not run `isearch-exit` when Ctrl-C ends the search. The flag is cleared only by a later search that ends normally.
   - Probes: Ctrl-R, Ctrl-C, then Ctrl-C: 16 goblin rows; then Ctrl-G: 24. It also carries over: Ctrl-R, Ctrl-C, run a command, then Ctrl-C at the *next* prompt: 16 rows.
   - The new test misses it, because it ends a second search with Ctrl-G before its final Ctrl-C.
   - Suggestion: clear the flag in `__goblin_lline`, and in `TRAPINT` once it has skipped the transient for that search. Not tried in that form. Clearing it in `line-pre-redraw` is not enough: that also runs during the search, and the goblin is then lost on Ctrl-R, Ctrl-C. Test Ctrl-R, Ctrl-C, Ctrl-C on the same line and at the next prompt.

3. **should-fix** `zsh.sh:282-283`: `send-break` and `accept-line` are wrapped only while they are the builtin, so with zsh-autosuggestions loaded before us Ctrl-G still leaves the goblin (16 rows after one Ctrl-G, 24 after two reloads).
   - That is the order the README asks for ("Put it last"), and zsh-autosuggestions wraps all widgets at its first precmd, before ours. Any other plugin or user widget on `send-break` has the same effect.
   - The `accept-line` guard fails the same way, but there `line-finish` still does the transient unless a user's hook fails too (own `accept-line` plus a failing hook: 24 rows).
   - Suggestion: when the widget is `user:*`, keep it with `zle -A send-break __goblin_osb` (same for `accept-line`) and call it from our wrapper. Do this once per shell (a marker that a re-load does not reset), or a second load would chain to itself. Tried in the copy: one goblin with autosuggestions and syntax-highlighting before or after us, after two reloads, and with the user's own `accept-line` plus a failing hook; no recursion. Test with a stand-in that wraps both widgets in an earlier precmd hook.

4. **should-fix** `zsh.sh:134`, `:137`: rows are counted in characters, not in cells, so wide text (CJK, emoji) is counted at half its size.
   - Probe: 900 wide characters at 80 columns: `__goblin_rows` says 12, the text takes 23. In a 24-row window the goblin then stays and the flood of round 1 comes back. That last step follows from the numbers; my screen model has no wide cells, so I did not see it.
   - Suggestion: `${(m)#bl[i]}` and `${(m)#pl[-1]}`. Tried for the buffer: 23. Tabs and control characters are also wider than one cell; a rough allowance is enough.

5. **nit** `accept-and-hold` together with a user's failing `zle-line-finish` still leaves goblins (24 rows after one accept-and-hold and two more lines). `accept-line-and-down-history` probably behaves the same; it was not tested on its own. Without a failing hook both are fine. A rare combination.
6. **nit** `zsh.sh:173`: Enter in a widget that asks something on the same line (`read-from-minibuffer`, `recursive-edit`) removes the goblin while the prompt goes on, and no small face replaces it. It is back after the next Enter. Same kind of limit as the menu case; mention it there.
7. **nit** Leaving a nested zsh with Ctrl-D on an empty line leaves its goblin above the outer prompt (16 rows). My first-round run already showed this and I failed to report it. zsh runs no hook that can redraw at that point; add it to "Known limits".
8. **nit** A widget that prints with `zle -I` leaves the old goblin above its output. Round 1 named it inside finding 4; it is not in "Known limits" yet.
9. **nit** `zsh.sh:130`: the prompt's escape sequences count as visible characters. A one-line prompt with 40 true-colour pieces gets no goblin in a 24-row window (it does in 30 rows). Suggestion: remove `%{...%}` before expanding.
10. **nit** `zsh.sh:285`: a *stopped* job (Ctrl-Z in an editor) also hides the goblin for as long as it exists, although it cannot end by itself. The README says "still running". Suggestion: look only for `running` in `$jobstates`, or change the README.
11. **nit** Tests: 101 s in the notes against 40 s in the acceptance line. Raising the limit to 120 s is reasonable; that is the owner's or architect's line in `tasks.md`. The merged tests left blocks of up to 20 empty lines in `tests/test_t32_transient.py`.

## The two open cases

Both are acceptable to ship as documented limits.
- **Completion list taller than the window:** 8 rows in the scrollback once per such list, nothing repeats, the current prompt is right, and without the goblin zsh also leaves the old prompt line there. Wrapping every completion widget would risk more than it gains.
- **Ctrl-C that ends only a menu selection:** at worst no goblin until Enter; no second goblin and the typed line is intact. In my probe a single goblin was on screen afterwards.

## What was checked (no finding)

- Wrapping in a plain shell: Enter, Ctrl-G and Ctrl-C give one goblin; the same after two `source ~/.zshrc`, with no recursion.
- Plugins loaded after us (autosuggestions, syntax-highlighting), a user widget that saves and calls ours, and widgets wrapped in a later precmd hook: one goblin, also after two reloads. syntax-highlighting alone before us: one goblin.
- `bindkey -v`: Enter from command mode and `/` search. M-x with a widget name, and Ctrl-G in M-x: the goblin stays. Accept-and-hold without a failing hook: one goblin.
- Type-ahead, Ctrl-C bursts, Ctrl-C at PS2 and during a slow completion, Ctrl-Z and `fg`, shrinking the window, `prompt_subst`, exact width limit: as in round 1.
- 12 selected tests of `test_t32_transient.py` passed in 43 s. I did not run the whole file or the full suite, to keep the load low.
- `bash.sh`, `cli.py` and `animate.py` are not in this diff. Zsh coverage that round 1 listed as lost is back (second terminal, commit session, nested shell).
- Hook cost with the stub: 7.3 ms with `redraw` on, 2.0 ms off, on a busy machine (5.2 and 1.0 ms in round 1).
- Privacy: no names, emails or absolute local paths in the diff; the commit uses the noreply address.
- Not checked: real powerlevel10k, starship and oh-my-zsh, and real terminal windows (T32b, owner).

CHANGES NEEDED
