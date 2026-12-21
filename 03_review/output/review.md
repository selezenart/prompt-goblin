# Review: Round 21, T32a, simpler version (no Ctrl-C trap of ours, widgets wrapped once per load, zsh)

Scope: `git diff 5216194 4b181e5` on `build/round-21`, read together with the earlier rounds.

## First: the shell died on the new code

- **Not from Ctrl-C.** 0 deaths in about 11,000 Ctrl-C presses at a goblin that was seen moving.
- **From SIGALRM, the signal of our own sleepy-time trap.** zsh crashed with a segmentation fault 24 times in 2350 injected signals. It is the same crash as before: a null pointer in `memmove` below `getbyte` in `zle.so`.
- I sent those signals from outside, at random moments. With the shell's own idle timer I could not make it happen: 0 deaths in 1200 idle periods.
- The owner decided that the feature is dropped if the shell dies even once on the new code. Whether a death that needed an injected signal counts is the owner's decision, not mine. The code path is real and runs once per idle period.

**Verdict: CHANGES NEEDED (1 blocker, 2 should-fix, 4 notes).**

How I checked: scratch copies of `4b181e5` (zsh 5.9 on macOS, pty, stub goblin, isolated HOME, ZDOTDIR, XDG_* and USELESS_FRIENDS_EVENTS), up to 3 sessions in parallel. Plugins were stand-ins; nothing was downloaded. No source or test file was changed. All `zsh.sh` references are to `src/prompt_goblin/hooks/zsh.sh`.

## Findings

1. **blocker** `zsh.sh:401-406`: `TRAPALRM` calls `__goblin_lstop none`, which removes the `zle -F` handler and closes its file from inside a signal trap, while zle may be polling. This is the pattern that was removed for Ctrl-C.
   - Older rounds have the same line; I had not looked at this trap before.

   | Test, 0.02 s steps unless noted | Signals or idle periods | Deaths |
   |---|---|---|
   | SIGALRM sent from outside, a letter typed first | 1520 | 23 |
   | the same, nothing typed | 500 | 1 |
   | the same, 0.2 s steps | 330 | 0 |
   | `redraw` off, SIGALRM sent | 500 | 0 |
   | the shell's own timer (`TMOUT` 1 s), several step times | 1200 | 0 |
   | trial fix (below), SIGALRM sent | 1860 | 0 |

   - Why the real timer hits it so rarely: the signal must arrive in the same instant as a frame, and the ticker's deadline usually ends it just before the alarm. A scratch copy whose ticker outlives the alarm also survived 771 idle periods. So in daily use the chance per idle period is very small, but I cannot give a number and it is not zero.
   - Reproduction: moving goblin at 0.02 s steps, type `q`, wait 0.03 to 0.11 s, `kill -ALRM` to the shell, press Enter, repeat. About 1 death in 70.
   - Suggestion: in `TRAPALRM` only stop the ticker process (`kill $__goblin_lpid`) and swap the frames. The tick handler then sees the end of the pipe and removes itself outside the trap. In my copy this gave 0 deaths in 1860 signals, where about 28 were to be expected. The sleepy face still appeared.

2. **should-fix** `zsh.sh:108` (tick handler): a lost Ctrl-C can leave the shell in a lasting bad state.
   - The goblin stands still at this and every later prompt. In most cases Ctrl-C at the prompt then does nothing until another key is pressed.
   - Seen in 17 of 112 short sessions (4270 presses at 0.02 s). In 1714 presses of another run it happened 5 times. One long session lost 707 of 716 presses this way.
   - The shell stays usable: a second Ctrl-C always worked, Ctrl-C still stops running commands and loops at once, and `exec zsh` repairs it.
   - Not seen in 720 presses at the real speeds (0.2 s steps, and the `ok` mood), where 1 press was lost. Older code has it too (9 of 109 sessions of `9bef6b6` in the same script).
   - Cause not found; it follows a Ctrl-C that aborts our handler.
   - Suggestion: find the cause, or add to "Known limits": the goblin can stop moving after such a Ctrl-C, and `exec zsh` brings it back.

3. **should-fix** `zsh.sh:294-299`: after a second `source` we can wrongly decide not to wrap.
   - The check looks for *any* widget that points to our wrapper. A leftover copy that the plugin saved earlier is enough, even when the widget on top no longer leads to us.
   - Reproduction: own `accept-line`, plugin stand-in before us, a user `zle-line-finish` that fails, then `source`: the goblin stays above the finished line on every Enter (16 rows). Before the `source` it is right.
   - Without a failing user hook the goblin is still gone on Enter, because `line-finish` does the work. Ctrl-G was right too.
   - Suggestion: follow the chain from the widget on top, or accept it and write it down. It needs three things at once, so it is not urgent.

4. **note** With the plugin loaded before us, its own wrapper runs twice per Enter from the second prompt on (P P M). The user's widget and the command run once. A plugin that counts or logs would notice.
5. **note** `tests/test_t32_transient.py:1045`: `2 if keys == "\x03" else 2` always gives 2. The comment says Ctrl-G takes the goblin away, so the expected number is worth writing out.
6. **note** `Term.press_lossy` counts repeats in `self.lost`, but no test reads it. A rise in lost keys would stay hidden there. `Term.press` and `Term.abort` no longer hide anything.
7. **note** `_tools/ctrlc_stress.py` and its test do not check that the goblin still moves. Because of finding 2, a session can freeze early and the remaining presses then test nothing. The builder's 2250 presses may be affected; I did not re-run them. The test with 40 presses is a smoke test only: at the old death rate it would miss the bug about 9 times in 10. The tool also never sends SIGALRM. The comment at `zsh.sh:253` still speaks of a Ctrl-C trap.

## 1. How strong is the Ctrl-C evidence?

Only presses at a goblin that was seen moving are counted. Old and new code ran with the same scripts; the first script ran them side by side.

| Script, 0.02 s steps | New code: presses, deaths | Old code: presses, deaths |
|---|---|---|
| `fs` (the timing that killed the old code in round 3, sessions of 40) | 4100, 0 | 4802, 9 |
| `live` (Ctrl-C after a seen movement) | 6899, 0 | 4627, 1 |

- At the old rate, about 9 deaths were to be expected on the new code. The chance of seeing none is about 1 in 10,000. So the Ctrl-C crash is gone, or at least far rarer.
- The upper limit (95 %) for the new code is about 1 death in 3600 presses at this stress speed. Real steps are 10 to 150 times slower.
- Reading the code agrees: on Ctrl-C at the prompt nothing of ours runs in a trap any more.
- Also run, without a check that the goblin moved: two Ctrl-C in quick succession 600 presses, during a search 600, in a completion menu 600: 0 deaths. My first 3116 presses in long sessions had 0 deaths too, but part of them hit a frozen goblin, so I do not count them.
- Lost Ctrl-C: 669 of 4270 (16 %) at 0.02 s; 1 of 360 at 0.2 s; 0 of 360 in the `ok` mood.

**Other paths that remove the handler or close its file (by reading):**
- Tick handler (end of pipe, resize, changed PROMPT), `line-pre-redraw`, `line-init`, `accept-line`, `send-break`, precmd, preexec: all run in the normal flow, not in a trap.
- `TRAPALRM`: finding 1.
- `zshexit`: can run from a hang-up signal, but then the shell is ending anyway.
- `source` of our hook from a user's own signal trap would do the same as finding 1. Not run.

## 2. Plugin that wraps at every prompt

Nine Enters each, plugin before and after us, and with two extra `source`: the user's own widget ran once on every Enter, the command ran 9 of 9 times, and the goblin was gone each time. Our 25 functions stayed 25. The plugin stopped growing at 4 functions (before us) or 2 (after us).

## 3. After Ctrl-C

60 aborts in a row at 0.2 s steps: a new line each time, one child process, 5 open files before and after, and the newest goblin moves. After one abort and the next Enter there are two goblins on screen: the documented still one and the new one.

## 4. Re-source from an older hook

A shell that had loaded `9bef6b6` or `f2a88d1` and then sources the new file: our old `TRAPINT` is gone, a user's own stays, and Enter, Ctrl-C and Ctrl-G work with one ticker.

## Not run

- The builder's tests, the full suite, Python 3.9, bash (its file is not in this diff).
- Real plugins and themes, Linux, other zsh versions, real terminal windows.
- Privacy: no names, emails or absolute local paths in the diff.

CHANGES NEEDED
