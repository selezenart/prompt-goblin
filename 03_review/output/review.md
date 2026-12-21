# Review: Round 20, T31a (the greeting goblin moves until the first command, zsh)

Scope: `git diff ede4e60..HEAD` on `build/round-20` (one commit, 2f8f8e9): `hooks/zsh.sh`, `cli.py` (status arguments, `_live_output`), `animate.py` (`_lines`, `steps`), `tests/stub_goblin.sh`, new `tests/vtscreen.py` and `tests/test_t31_live.py`, three edited old tests, `README.md`. Checked against `design-t31.md`, the T31a entry in `tasks.md` and `02_build/output/T31a.md`. Probes ran in a scratch copy of the tree with zsh 5.9 in a pty, using the test harness's isolated HOME, ZDOTDIR, XDG_* and USELESS_FRIENDS_EVENTS. The real repo was not changed.

**Verdict: CHANGES NEEDED (1 blocker, 2 should-fix, 4 nits).**

## Findings

1. **blocker** `src/prompt_goblin/hooks/zsh.sh:153` (`zle -F -w $fd __goblin_ltick`), with `:101-102`: the handler runs as a widget, so every frame change sets `LASTWIDGET` to `__goblin_ltick` and resets zle's "last command" state. Widgets that continue from the previous key then break while the goblin moves. This happens in the first prompt, which is exactly where users press Up to recall a command.
   - Reproduced in a pty (stub frames, a tick between two keys). The control run, with no tick, passes:
     - `up-line-or-beginning-search` (oh-my-zsh binds it to Up by default), history `echo alpha-one`, `echo beta`, `echo alpha-two`. Typing `echo al`, Up, tick, Up stays on `echo alpha-two` (the search restarts with the whole line as its prefix). The control run goes on to `echo alpha-one`.
     - `yank` then `yank-pop` (Esc-y) after a tick: the line still shows `two` and does not cycle to `one`.
     - Repeated kills (consecutive `^W`) and anything that checks `$LASTWIDGET` (also `history-substring-search`, `copy-earlier-word`) are affected the same way.
   - This breaks the design goal "typing, completion and editing work as usual" (design-t31 Goal, §1). The existing tests do not cover it.
   - Suggestion: install a plain handler (`zle -F $fd __goblin_ltick`, without `-w`). A plain handler leaves `LASTWIDGET` alone, and `zle reset-prompt` works from it (pure and zsh-async do the same). I checked this in the scratch copy: both probes then pass and the other 31 tests stay green, but `test_menu_select_listing_stays` fails. Inside a plain handler the zle parameters are unset (`LASTWIDGET` is empty, as logged). So the completion-skip rule needs another source for the last widget, for example a `zle-line-pre-redraw` hook (via `add-zle-hook-widget`) that stores `$LASTWIDGET` in `__goblin_llw`. The `__goblin_ltick` self-filter at `:102` can then go. Add the two probes above as tests: Up with `up-line-or-beginning-search` across a tick, and `yank-pop` across a tick.

2. **should-fix** `src/prompt_goblin/hooks/zsh.sh:95` with `:87`: when someone *edits* our PROMPT instead of replacing it, the frame stays in `PROMPT` for good. Examples are a vi-mode indicator that does `PROMPT=${PROMPT/INS/NRM}` in `zle-keymap-select`, or a precmd that substitutes a segment. The `leave` path clears `__goblin_lset` and leaves PROMPT alone, so `__goblin_lrestore` in preexec/precmd can no longer recognise and remove it. Reproduced: a `^T` widget doing `PROMPT=${PROMPT/PGMARK/QQMARK}; zle reset-prompt`, then three commands. A frozen 8-row goblin was drawn above every later prompt, and it can be the eyes-shut frame. Suggestion: on `leave`, if `$PROMPT` starts with the current frame plus a newline, strip that prefix (`PROMPT=${PROMPT#"$frame"$'\n'}`) and then stop. Only a full replacement should be left untouched. Add a test with an in-place substitution.

3. **should-fix** `tests/test_t29_redraw.py:360-361` (`test_real_new_terminal_greets_ok_after_a_stored_sad`): the extra `t.cmd_out("true")` runs for bash too, and its output is never checked. In bash, the test used to check that the *first* command after a greeting from a stored `sad` draws no picture. Now it only checks the second command. That weakens a bash check that T31 did not need to touch (the task allows changes "only where the greeting now sits in the first prompt"). Suggestion: run the extra command only for zsh, or check it per shell: `pics(first, "ok") == (1 if shell == "zsh" else 0)` (zsh redraws the still frame on Enter), and keep the original assertion on the command after it.

4. **nit** `tests/test_t31_live.py:82-91` (`test_live_percent_in_text_is_doubled`): the test runs its own copy of the regex and then `assert cli._live_output`, which is always true. `_live_output`'s `%`-doubling and wrapping are never run on text that contains `%`. Suggestion: call `cli._live_output` with a `head` that contains `100%` (monkeypatch `sprites.color_level` and the config), and check the output rows.

5. **nit** `src/prompt_goblin/hooks/zsh.sh` `__goblin_linit` with `src/prompt_goblin/cli.py:399`: in a non-UTF-8 locale (`LC_ALL=C`, common over ssh), Python switches to UTF-8 mode by itself, so the encode check passes and the renderer prints `▄` (3 rows contain it). zsh in the C locale counts each `▄` as 3 columns, so zle computes the prompt rows' widths wrong. On a narrow window that can mis-count wrapped lines on reset-prompt. Verified: `LC_ALL=C zsh -c 'x=▄; print ${#x}'` prints 3. Suggestion: in `__goblin_linit`, also require `[[ -o multibyte ]]` and that `${#${:-▄}} == 1` (written as `$'\u2584'`), else fall back to the still greeting.

6. **nit** `01_architecture/output/design-t31.md:36`: still says `pglive <d1> <d2>...`. The implementation added `<width>` (recorded as a deviation in the notes). Update §2.1 so the design and the code agree.

7. **nit** `tests/test_t31_live.py:542`: the comment says "eyes shut for 0.4 s of 5.6". The ok loop is 2.8 s + 0.2 s (eyes shut for 0.2 s of 3.0). The test logic is fine. Also, the file took 25.6 s here while the parallel suite was running (the notes say 25-35 s), close to the 30 s limit in the acceptance criteria. Watch it on CI.

## What was checked (no finding)

- **Stop paths, measured in a pty**:
  - Enter, empty Enter and Ctrl-C at the prompt: line-finish or precmd kills the ticker and closes the fd.
  - preexec covers `source`, `exec zsh` and `exit`, and `zshexit` covers EOF.
  - SIGHUP to the shell: the ticker is gone in 0.06 s (zshexit ran). The ticker sits in its own background process group, so terminal signals do not reach it and EPIPE is only the fallback.
  - Deadline: EOF leaves the still frame. Resize: still frame or base prompt. PROMPT replaced by others: the goblin is left alone.
  - A re-load while it moves stops it first. With NOTIFY/MONITOR on there is no job message.
  - After every probe: no child of the shell left, no fd. Nothing of mine is left running.
- **Only zle writes**: the renderer runs in `$(...)` with stdin `/dev/null`, and the ticker writes only to its pipe. The init fallback is the T28 still greeting. Bracketed paste across 30 ms ticks stays intact, and so does the "do you wish to see all" completion query.
- **Coexistence**: a user's `zle -F` handler, their `line-finish` hook and `zshexit` still run (test). `KSH_ARRAYS NO_UNSET ERR_EXIT PROMPT_SUBST` and `SH_WORD_SPLIT NO_NOMATCH POSIX_BUILTINS` with `source` while it moves: fine (probes). `set -u`/`set -e` rc (test). `NO_PROMPT_PERCENT` falls back to the still greeting.
- **Frames**: every escape sits inside `%{...%}` and literal `%` is doubled. The frame text is only fixed status words and numbers, so PROMPT_SUBST cannot inject anything.
- **Screen**: one still goblin after Enter, empty Enter and Ctrl-C (Ctrl-C leaves the last frame, as in design §3). T29: the first command draws no second picture (real-goblin test).
- **Unchanged parts**: with `greet` off there is no ticker and no extra `status` call. `bash.sh` and `goblin prompt`/`record` are unchanged.
- **Python 3.9**: no new syntax.
- **Privacy**: no names, emails or absolute local paths in the diff. The commit author is the noreply handle.

CHANGES NEEDED
