# Review: Round 21, T32a (the goblin always above the current prompt, gone on Enter, zsh)

Scope: `git diff 4485c6f..055dbea` on `build/round-21` (one commit), against `design-t32.md`, the T32a entry in `tasks.md` and `02_build/output/T32a.md`.

How I checked: about 60 pty probes (zsh 5.9, the stub goblin, the repo's own `Term` harness and screen model) in a scratch copy with isolated HOME, ZDOTDIR, XDG_* and USELESS_FRIENDS_EVENTS. The real repo's code and tests were not changed. The full suite was not run (the tester does that).

**Verdict: CHANGES NEEDED (2 blockers, 5 should-fix, 5 nits).**

All `zsh.sh` references are to `src/prompt_goblin/hooks/zsh.sh`.

## Findings

1. **blocker** `zsh.sh:89` (with `:62`, `:215`, `:246`, `:137`, `:146`): a frozen goblin gets into the user's PROMPT for good.
   - Cause: `__goblin_lstop none` empties `__goblin_lset` when PROMPT is no longer exactly ours. `preexec`, `precmd` and `line-init` call `__goblin_lstop` *before* `__goblin_lrestore`, so the restore no longer knows which frame to cut. Only the tick handler (`:111`) has the right order, and that is the only path the existing test waits for.
   - `__goblin_lrestore` also cuts the frame only at the very start of PROMPT, and `__goblin_lfinish` does nothing for an edited PROMPT.
   - Probes:
     - A widget runs `PROMPT=${PROMPT/PGMARK/QQMARK}; zle reset-prompt`, then Enter before the next tick (up to 3 s in the `ok` mood). After 3 commands there are 5 goblins on screen: one stays on every finished line and two are stacked at each new prompt.
     - The same with a vi-mode indicator that edits PROMPT in `zle-keymap-select`: 4 goblins after 2 commands.
     - A precmd hook after ours that does `PROMPT="(env) $PROMPT"` or `PROMPT="${PROMPT}! "`: the goblin is marked off, but its frozen picture is above every later prompt.
     - An edit while the goblin sleeps (no ticker): the picture stays on the finished line.
   - Suggestion: do not clear `__goblin_lset` in `__goblin_lstop`; in `__goblin_lrestore` cut the frame wherever it is (`PROMPT=${PROMPT/"$fr"$'\n'/}`); in `__goblin_lfinish` call `__goblin_lrestore` whenever `__goblin_lset` is set. I tried exactly this in the copy: all five probes were clean and the 10 related tests passed. Add tests that press Enter *before* the tick, and one for a hook that wraps PROMPT.

2. **blocker** `zsh.sh:127-128`: a long line that wraps floods the scrollback with goblins.
   - The tall-buffer check counts newlines only, so a wrapped line counts as 1. Once prompt plus buffer is higher than the window, each tick scrolls 8 more rows out.
   - Probe (24x80, 0.2 s steps, one 1700-character line pasted): 30 goblin rows in the scrollback after 1 s, 54 after 2 s; with nobody typing, 120 lines were added in 5 s. With `redraw` off: 0. The user's earlier output is pushed away for as long as the line is there.
   - The fixed `LINES - 10` also ignores a prompt of several lines and `POSTDISPLAY` (autosuggestions).
   - Suggestion: count screen rows: for each buffer line `1 + length / COLUMNS`, plus the rows of the user's prompt, plus POSTDISPLAY; drop the goblin when that and the 8 rows do not fit. Test with a wrapped paste and with a two-line PROMPT.

3. **should-fix** `zsh.sh:251` (line-finish is the only transient path besides Ctrl-C): Ctrl-G at the prompt leaves the old goblin on screen (16 rows in the probe).
   - `send-break` is the default emacs binding of Ctrl-G and skips `zle-line-finish`, as design-t32 §1 already notes for `send-break`.
   - Suggestion: wrap `send-break` (transient, then `zle .send-break`), keeping a user's own widget, and test Ctrl-G at the prompt, in Ctrl-R and in a menu. Not tried here.

4. **should-fix** `zsh.sh:200` / `README.md:44`: when a background job ends while the user is at the prompt, there are two goblins, and the old one stays after Enter.
   - Probe: `sleep 1 &`, then type. zsh (NOTIFY is on by default) prints `[1] + done` and draws the prompt again below. The same happens with any widget that uses `zle -I` and prints.
   - This is ordinary use and breaks "one goblin on screen, none in the scrollback".
   - Suggestion: do not show the goblin at a prompt while jobs are running (`$#jobstates` in precmd, with NOTIFY on), or have the owner accept it and say so in the README.

5. **should-fix** `zsh.sh:250-252`: a user's own `zle-line-finish` that returns non-zero stops ours, so every goblin stays on screen (16 rows after one command).
   - `add-zle-hook-widget` runs the user's widget first and stops at the first failure. `[[ -n $x ]] && ...` as the last line of a hook is enough. The same applies to `line-init` and `line-pre-redraw`.
   - Suggestion: give our hooks a lower order than the existing ones, or detect in `preexec` that the transient did not run and turn the goblin off for this shell. Add a test.

6. **should-fix** `zsh.sh:118`: a completion list longer than the window leaves a goblin in the scrollback.
   - Probe: 300 files, `ls file` Tab, 24 rows: zsh prints the list and draws the prompt again below it; 8 goblin rows are in the scrollback.
   - Suggestion: if it cannot be avoided, document it with finding 4; otherwise drop the goblin before a list that does not fit.

7. **should-fix** `zsh.sh:362-366`: Ctrl-C that ends only a Ctrl-R search or a menu selection removes the goblin while the same prompt goes on.
   - Until the next Enter there is no goblin, no small face and no exit badge. With `redraw` off the small face stays.
   - `line-init` does not run again, so nothing puts it back.
   - Suggestion: re-install at the next `line-pre-redraw` when `__goblin_gob` is set and `__goblin_lset` is empty, or fall back to the small face there.

8. **nit** `zsh.sh:110-114`: a theme that sets PROMPT asynchronously (a `zle -F` callback after git status, as Pure does) is never marked off. The goblin shows for a moment and disappears at most prompts, so the prompt jumps by 8 rows. Suggestion: also set `__goblin_off=1` when PROMPT was *replaced* (not only edited) while it moved.
9. **nit** `zsh.sh:362`: having a `TRAPINT` changes one running command. Ctrl-C during `sleep 4 & wait` now returns at once; without our trap zsh waits until the job ends (3.4 s in the probe, twice each way). It is arguably better, but not "exactly as before". Mention it in the notes.
10. **nit** cost: `__goblin_precmd` with the stub takes 5.2 ms with `redraw` on and 1.0 ms with it off (mean of 30). Design-t32 §2 says 0.5 ms for the ticker and 0.04 ms for composing. Still small beside the 21 ms Python call; correct the table.
11. **nit** `tests/test_t32_transient.py`: 78-85 s in the notes; 105 s here together with `test_hotpath.py`, while another suite ran. The acceptance line says under 40 s. Suggestion: join cases that share a shell, or change the limit in `tasks.md`. No flaky test in my one run. Leftover names: `t.run_plain`, `t.run_`, `t.run_narrow` are assigned and never used.
12. **nit** `README.md:44`: one paragraph of 15 sentences, and "does not use `redraw` for zsh-style moves" is hard to read. Split it, and correct the "one goblin, none in the scrollback" promise to whatever remains after findings 3-6.

## Coverage lost in the rewritten tests

- zsh: a second open terminal following a mood change made elsewhere (`test_real_second_terminal...` and `test_wake_in_a_new_terminal...` are now bash only).
- zsh: a session with a real git commit (`test_realistic_session...` is bash only; the new real-goblin test covers fail and pet).
- zsh: the first prompt in a nested shell with `redraw` on (`test_one_picture_per_prompt_and_reload_and_nested...`).
- `test_fallbacks_draw_one_text_picture...`: the `no_color` branch in its body is now dead code (`tests/test_t29_acceptance.py:112`).
- The rest of the removed T29/T31 cases have an equivalent in the new file.

## What was checked (no finding)

- Ctrl-C with a running command, `redraw` on against off: 16 of 17 cases give the same screen and exit code (loops, `||` and `;` lists, `read`, `always`, pipe, subshell, `$(...)`, function, `vared`, `select`, `zselect`, sourced file). The 17th is finding 9. Exit code 130 and `ZLE_LINE_ABORTED` after Ctrl-C at the prompt are the same.
- Bursts of Ctrl-C, Ctrl-C at PS2 and in a slow completion, type-ahead, Ctrl-Z and `fg`: one goblin.
- Ticker: killed on every tested path; also gone after SIGKILL of the shell (0.2 s and 3 s steps). If the ticker is killed from outside, the still goblin stays and the next prompt is normal. PID reuse: at EOF the pid is not killed, and a stop before EOF is read needs the ticker to have just hit its deadline; I consider that negligible. `$!` behaves the same with `redraw` on and off.
- Options: `ksh_arrays`, `no_unset err_return`, `err_exit`, `transient_rprompt prompt_bang`, `posix_traps`, `posix_builtins`, `no_monitor`, `ksh_glob glob_subst`, `single_line_zle` and others: one goblin, no messages. `prompt_subst` prompts and RPROMPT stay expanded while it moves. `no_multibyte`: small face.
- Width limit exact (62 columns off, 63 on, no leftover row). Shrinking to 70 columns and pressing Enter before the tick: clean. The terminal's own reflow is for the owner (T32b).
- A vi-mode indicator in `RPS1`: the user's text is kept, the badge does not come back.
- `goblin prompt` without `--head`: byte-identical to the base on 12 calls (zsh and bash), on Python 3.14 and 3.9.6. `test_hotpath.py` is green; no new import.
- `bash.sh` is not in the diff. No T29/T31 leftovers in the zsh hook or `cli.py`.
- `test_t32_transient.py` and `test_hotpath.py`: 49 passed.
- Privacy: no names, emails or absolute local paths in the diff; the commit uses the GitHub handle and the noreply address.
- Not checked: real powerlevel10k, starship and oh-my-zsh (not installed here; only stand-ins), and real terminal windows.

CHANGES NEEDED
