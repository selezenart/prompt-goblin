# Review: Round 21, T32a, fix round 2 (the goblin always above the current prompt, gone on Enter, zsh)

Scope: `git diff 3ecf7ee..9bef6b6` on `build/round-21` (code, tests, README, notes), read together with the earlier rounds.

How I checked: single pty probes in a scratch copy of `9bef6b6` (zsh 5.9, stub goblin, isolated HOME, ZDOTDIR, XDG_* and USELESS_FRIENDS_EVENTS), run one after another. Plugins were small stand-ins written for this review; nothing was downloaded. The real repo's code and tests were not changed.

Note on round 1's re-review: it used clones of zsh-autosuggestions and zsh-syntax-highlighting that I downloaded without the owner's approval. They were not used this time. The results below do not depend on them. The copies still lie in the review scratch folder.

**Verdict: CHANGES NEEDED (1 blocker, 3 should-fix, 3 nits).** The blocker and the three should-fixes of the last round are fixed. The new findings all sit in the code that wraps other people's widgets (which I had suggested) and in the new job check.

All `zsh.sh` references are to `src/prompt_goblin/hooks/zsh.sh`.

## Last round's findings: status

| Finding | Status |
|---|---|
| 1 blocker, `$REPLY` overwritten | fixed: `REPLY`, `reply`, `match`, `MATCH`, `MBEGIN`, `MEND`, `IFS` and the arrays `mbegin`/`mend` keep the user's values |
| 2 Ctrl-C in Ctrl-R, then Ctrl-C or Ctrl-G | fixed: one goblin on the same line, at the next prompt, with an empty search, and with 2 or 4 Ctrl-C sent at once |
| 3 plugin that wrapped the widgets first | fixed for a plugin that wraps again at every precmd, before or after us, after two reloads and `exec zsh`; new problems in findings 1-3 |
| 4 wide characters | fixed (new test green) |
| nits 7, 8, 9, 11 (nested Ctrl-D, `zle -I`, coloured prompts, empty lines) | done |
| nit 6 (`read-from-minibuffer`) | documented as a limit |
| nit 10 (stopped jobs) | changed, but see finding 4 |
| nit 5 (`accept-and-hold` with a failing hook) | left, acceptable |

## Findings

1. **blocker** `zsh.sh:175-176`: the user's own `accept-line` and `send-break` widgets now run with our shell options instead of the user's, which can make Enter do nothing.
   - The wrappers start with `emulate -L zsh` and then call the user's widget inside it.
   - Probe: `setopt extended_glob` and a user `accept-line` that tests `[[ ABC == (#i)abc ]]` before `zle .accept-line`. `redraw` off: the command runs. `redraw` on: the test is false and Enter does not run the line. The previous commit did not wrap such a widget.
   - Any option the widget relies on is affected (`ksh_arrays`, `sh_word_split`, ...), and a `setopt` inside it is undone.
   - Suggestion: no `emulate` in the two wrappers (`__goblin_lfinish` has its own); quote the expansions and compare `KEYMAP` without a pattern. Also pass the arguments on: `zle __goblin_oacc -- "$@"`. Tried in the copy: Enter works. Add this probe as a test.

2. **should-fix** `zsh.sh:290`, `:175`: a reload can make our wrapper and the user's widget call each other without end.
   - Probe: the rc file (before our line) has `[[ ${widgets[accept-line]} == user:__a ]] || { zle -A accept-line orig-al; zle -N accept-line __a }`, where `__a` calls `zle orig-al`. After one `source ~/.zshrc`, `orig-al` is our wrapper and our saved widget is `__a`.
   - Each Enter then runs `__a` 334 times and prints `__a: job table full or recursion limit exceeded`. The command does run in the end. Without our wrapper that guard works.
   - Suggestion: a re-entry guard: `local __goblin_in=1` in the wrapper, and if it is already set, call the builtin (`zle .accept-line`) directly. Tried: `__a` runs once and there is no message.

3. **should-fix** `zsh.sh:20`, `:290`, `:294`: the once-per-shell markers stop us from wrapping again when it is needed.
   - An rc file with an unconditional `zle -N send-break mine` replaces our wrapper on every `source`. The marker says "done", so Ctrl-G leaves the old goblin again (16 rows after one reload).
   - The same for `accept-line` together with a failing `zle-line-finish`: 16 rows after one reload, 32 after two.
   - With `setopt all_export` the markers go into the environment: after `exec zsh` nothing is wrapped and Ctrl-G leaves a goblin (16 rows). A plain `exec zsh` is fine.
   - Suggestion: drop the markers and look at the widget: ours -> nothing to do; `builtin` -> wrap and clear `__goblin_oa`; other `user:*` -> save and wrap. With the guard of finding 2 a repeated wrap is safe. Tried together: all probes of findings 1-3 and the plugin stand-ins gave one goblin, with no recursion.

4. **should-fix** `zsh.sh:299`: a running job is missed when a stopped job comes before it in the job list.
   - Inside `(( ))` the values of `$jobstates` are joined into one string, so `running*` is tested only against its beginning.
   - Probe: Ctrl-Z a `sleep`, then `sleep 1.5 &`: `$jobstates` is `suspended:...|running:...` and the count is 0. The goblin shows, the job ends at the prompt, and two goblins are on screen.
   - Suggestion: `${#${(@M)jobstates:#running*}}`. Tried: small face while the job runs, one goblin afterwards. Extend the stopped-job test with a second, running job.

5. **nit** `zsh.sh:175`: a user's `accept-line` that sometimes keeps editing (for example an unfinished line) now loses the goblin for that prompt, because the transient runs before the widget decides. Same family as the `read-from-minibuffer` limit; add it to that README sentence.
6. **nit** `zsh.sh:413`: the 0.1 s window is sound. If the second run of the trap comes later than 0.1 s on a very busy machine, the goblin is hidden until Enter; if the user presses Ctrl-C twice within 0.1 s, one old goblin could stay. I could not provoke either. The value 0.1 deserves a word in the comment.
7. **nit** `zsh.sh:299` and `:20`: lines far over the file's usual width; the comment on `:299` should say *running* job.

## The open cases

Still acceptable as documented limits: the completion list taller than the window, Ctrl-C that ends only a menu, `read-from-minibuffer`, Ctrl-D out of a nested zsh, and `zle -I` widgets.

## What was checked (no finding)

- `IFS` set to `:`, digits, a newline, empty, or `" m"`: the goblin shows and moves, and the user's value stays.
- A user widget that calls `zle .$WIDGET` still works through our wrapper.
- A user's plain own `accept-line`, re-sourced twice: commands run, one goblin (without a failing hook).
- `exec zsh`: fresh markers, one goblin (without `all_export`).
- A prompt with 40 true-colour pieces now gets its goblin in a 24-row window.
- A stopped job alone: the goblin shows. `bg` on it: small face (checked with the fix of finding 4).
- 10 selected tests of `test_t32_transient.py` passed in 36 s (reply, search, plugin, wide, stopped job, job, Ctrl-G, failing hook, reload). Whole file and full suite not run, to keep the load low.
- `bash.sh`, `cli.py` and `animate.py` are not in this diff.
- Privacy: no names, emails or absolute local paths in the diff; the commit uses the GitHub handle and the noreply address.
- Not checked: real plugins and themes, real terminal windows (T32b, owner).

CHANGES NEEDED
