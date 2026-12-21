# Review: Round 21, T32a, fix round 3 (the goblin always above the current prompt, gone on Enter, zsh)

Scope: `git diff 349eb38 f2a88d1` on `build/round-21`, read together with the earlier rounds.

How I checked: my own pty runs in scratch copies of `f2a88d1` (zsh 5.9 on macOS, stub goblin, isolated HOME, ZDOTDIR, XDG_* and USELESS_FRIENDS_EVENTS), one after another. Plugins were stand-ins written for this review; nothing was downloaded and the old plugin clones were not used. No source or test file was changed. The builder's tests were read, not run.

**Verdict: CHANGES NEEDED (2 blockers, 1 should-fix, 3 notes).** All findings of round 3 are fixed. Ctrl-C at a moving goblin can end the whole shell. That was already there in the previous commit; I missed it because I never pressed Ctrl-C often enough at random moments.

All `zsh.sh` references are to `src/prompt_goblin/hooks/zsh.sh`.

## Findings

1. **blocker** `zsh.sh:426-444` with `:81`: Ctrl-C at the prompt sometimes kills the interactive shell.
   - Reproduction: moving goblin, type `q`, wait a random moment, press Ctrl-C, repeat.

   | Hook and step time | Presses | Lost Ctrl-C | Shell deaths |
   |---|---|---|---|
   | `redraw` off | 743 | 0 | 0 |
   | `ok` mood, 3.0 s / 0.2 s steps | 200 | 0 | 0 |
   | 0.2 s steps (the real `panic` speed), completed runs | 1440 | 7 | 0 |
   | 0.2 s steps, one more run of at most 300 | not recorded | not recorded | 1 |
   | 0.02 s steps (stress, not a real speed) | 919 | 68 | 3 |
   | previous commit `9bef6b6`, 0.02 s steps | 1054 | 1 | 6 |

   - Of eight more stress sessions at 0.02 s (60 to 150 presses each), two also died and six survived. The rows are samples, not exact rates.
   - Two ways to die: a zsh segmentation fault, and an exit with status 1. The crash reports of the 0.2 s run and of one `9bef6b6` run both show a null pointer in `memmove` below `getbyte` in `zle.so`, while zle was waiting for a key.
   - Likely cause, not proven: the trap runs while zle is looking at its list of watched files, and our trap calls `zle -F $fd` (through `__goblin_lfinish` and `__goblin_lstop`), which frees that list. A copy whose trap does not touch zle had 0 deaths in 569 presses, but at these rates that is weak evidence. I do not know the cause of the exits with status 1.
   - The builder's notes report "one dead shell in 19 runs" and blame `zle -U`. It may well have been this.
   - Losing a shell means losing its unsaved state (variables, directory stack, background jobs). For a daily shell that is not acceptable at any rate I could measure.
   - Suggestion: the trap must not remove the `zle -F` handler or close its file. The safest version is no `TRAPINT` at all: the old goblin then stays above a line aborted with Ctrl-C, which is already the documented behaviour for users with their own INT trap. If the trap is kept, prove it with at least 2000 random presses at 0.02 s steps and no death. I tried one variant that redraws but keeps the handler; the goblin then stopped after some presses, so it is not a fix.

2. **blocker** `zsh.sh:290`, `:317`: with a plugin that re-wraps widgets at every prompt, the user's own `accept-line` is silently skipped from the second prompt on.
   - Reproduction: an own `accept-line` that logs `M` and calls `.accept-line`, plus a stand-in plugin that wraps `accept-line` at each precmd unless its own wrapper is on top, and logs `P`. Per Enter:

   | | 1st | 2nd | 3rd | 4th | 5th |
   |---|---|---|---|---|---|
   | `redraw` off | P M | P M | P M | P M | P M |
   | plugin loaded before us | P M | P | P | P | P |
   | plugin loaded after us | P M | P P | P P | P P | P P |

   - The command itself runs once. But a user widget that checks or changes the line (for example a "really delete?" question) no longer runs, without any message.
   - Cause: at each prompt the plugin wraps our wrapper, then we save the plugin's new wrapper over the old saved one. The way to the user's widget is gone, and the re-entry guard goes straight to the builtin.
   - The chain grows too: 2 new plugin functions per prompt (12 after 6 prompts; 2 with `redraw` off).
   - From what I know of zsh-autosuggestions it re-wraps in this way. I did not run the real plugin.
   - Suggestion: do not wrap at every prompt. Wrapping only at the first prompt after a load kept the user's widget running on every Enter and stopped the growth between reloads, and the self-guarding and failing-hook probes stayed clean. In that version the plugin's wrapper runs twice per Enter when it is loaded before us, so it needs one more step: do not save a wrapper that already leads back to ours. Add this probe as a test.

3. **should-fix** `tests/test_t32_transient.py` (`Term.press`, `Term.abort`): the tests press Ctrl-C again when the first one had no effect. That hides lost keys and gives no hint of finding 1. Add one test that presses Ctrl-C many times at random moments and fails if the shell dies.

4. **note** The documented limit, a Ctrl-C that lands in the tick handler is ignored:
   - 0.2 s steps: 7 of 1440 presses lost, 0.5 % (about 1 in 200). `ok` mood: 0 of 200. `redraw` off: 0 of 743. In every lost case I followed up (0.02 s and 0.2 s steps), a later key press still reached the line.
   - On its own this is acceptable for a daily shell: rare, visible at once, and the second press works. Together with finding 1 it is not, because the same keystroke can also end the shell.
   - The builder's "1 in 50 to 100 at the shortest steps" is higher than what I measured at the shortest real step.
5. **note** The README sentence about the ignored Ctrl-C is correct, but it must not stay the only thing said about Ctrl-C while finding 1 is open.
6. **note** An own `accept-line` that keeps editing still hides the goblin until the next Enter. It is documented now.

## Round 3 findings: status (each reproduced again)

| Finding | Result |
|---|---|
| 1 blocker, user widget ran with our options | fixed: `extended_glob` widget runs the line; `zle .$WIDGET` works |
| 2 endless calls after `source` | fixed: the self-guarding widget runs once per Enter (was 334 times), no message |
| 3 markers blocked wrapping again | fixed: own `send-break` re-sourced, own `accept-line` with a failing hook after two `source`, `all_export` with `exec zsh`: one goblin each |
| 4 running job behind a stopped one | fixed: small face while it runs, one goblin afterwards |
| 5 and 7 nits | done |
| 6 the 0.1 s window | gone, replaced by the state machine below |

## The other questions

- **Enter with our own code failing:** `__goblin_lfinish` with a fatal expansion error, returning 3, failing commands, removed, or with a read-only `PROMPT`: the command ran exactly once each time.
- **`$?` and options:** after `false` the prompt and `$?` show 1, and `setopt` prints the same before and after a prompt.
- **Search state:** two searches in a row, all nine pairs of endings (Enter, Ctrl-G, Ctrl-C), then Ctrl-C, Ctrl-G, Ctrl-C: one goblin each time. `__goblin_isr` was empty afterwards in the eight pairs where the value could be read; for Ctrl-G then Enter it was not on screen. Two or four Ctrl-C sent at once are also clean.
- `$REPLY`, `match`, `IFS` and the other variables of the earlier rounds are still untouched.

## Not run

- The builder's test file and the full suite; Python 3.9; bash (its file is not in this diff).
- Real plugins and themes, other zsh versions, Linux, real terminal windows.
- Privacy: no names, emails or absolute local paths in the diff.

CHANGES NEEDED
