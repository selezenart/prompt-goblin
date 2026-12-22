# Review: Round 21, T32a, focused re-check of the last fix (shell death, freeze, harm)

Scope: `git diff ac28681..50d5d8a`, only `src/prompt_goblin/hooks/zsh.sh` and the "Last fix" notes. This is not a full review. The newer commit `e27b7fb` changes only tests, README and notes; `zsh.sh` is the same file.

How I checked: my own harness from the last round, not the builder's tool. zsh 5.9 on macOS in a pty, stub goblin, isolated HOME, ZDOTDIR, XDG_* and USELESS_FRIENDS_EVENTS, at most 3 sessions in parallel, short sessions of 40 tries.
- A try counts only if both frames of the newest goblin were seen right before it.
- A **freeze** means the goblin was not moving and still did not move at the next two prompts.
- After SIGALRM I checked that the "z" face shows and that no ticker process is left.
- Nothing was downloaded. No tracked file other than this one and `check.md` was changed.

**Verdict: APPROVED for this scope (0 blocker, 0 should-fix, 3 notes).** No shell died. zsh wrote no new crash report during these runs (the count stayed at 31).

## Counts (all at a goblin seen moving)

| Run | Step | Tries | Lost keys | Freezes | Deaths |
|---|---|---|---|---|---|
| SIGALRM from outside | 0.02 s | 1761 | 0 (z face each time; no ticker left each time) | 0 | 0 |
| Ctrl-C | 0.02 s | 1545 | 311 | 0 | 0 |
| Ctrl-C | 0.2 s | 738 | 0 | 0 | 0 |
| mixed, same sessions: Ctrl-C | 0.02 s | 927 | 188 | 0 | 0 |
| mixed, same sessions: SIGALRM | 0.02 s | 973 | 0 (z face and no ticker each time) | 0 | 0 |
| **total** | | Ctrl-C 3210, SIGALRM 2734 | | **0** | **0** |

- Same harness on older code: SIGALRM killed zsh 23 times in 1520. At that rate about 41 deaths were to be expected in 2734; seeing none by chance is practically impossible.
- The lasting freeze appeared in 17 of 112 sessions on `4b181e5`. Here it appeared in none of 102 sessions.

## The six questions

1. **SIGALRM:** 2734 tries, no death (table). By reading, `TRAPALRM` (`zsh.sh:410-424`) only kills the ticker and swaps the frame; there is no `zle -F` and no close in it.
2. **Ctrl-C:** 2472 at 0.02 s and 738 at 0.2 s. Deaths, lost keys and freezes are counted separately in the table.
3. **Mixed:** 927 Ctrl-C and 973 SIGALRM in the same 49 sessions: no death, no freeze.
4. **`trap '' INT` in the handler (`zsh.sh:111`):** every result was the same with `redraw` on and off.
   - For no user trap, a user `TRAPINT`, and a user `trap '...' INT`: the trap state is the same before and after about 150 ticks.
   - The user's handler still fires at the prompt.
   - Ctrl-C ends a running `sleep 5` at once, in all three cases. With the user's `trap`, the rest of the line goes on, which is zsh's own rule.
   - I could not read the ignored-signal masks on macOS (`ps` gave no `sigignore` column). By reading, the handler starts no process; the ticker and `goblin prompt` are started from precmd, not from the handler.
5. **Healing a stale fd (`zsh.sh:116-120`), by reading only:** I found no way for it to close someone else's file.
   - It runs only when zle calls our handler for an fd other than our current ticker.
   - `__goblin_lstop` now removes the handler before it clears `__goblin_lfd` and closes the fd (`zsh.sh:83-87`). An interrupted stop can therefore leave an open fd without a handler, but never a handler on a closed number that could be given to someone else.
   - If another plugin registered its own `zle -F` on a reused number, zsh would replace our registration, so our handler would no longer be called for it.
   - I did not try to force this.
6. **Sleep and wake:** I confirm the builder's explanation. With the shell's own 1 s timer, the ticker stopped 0.27 to 0.66 s after Enter, always at the next full second. That is earlier than the alarm, which brought the "z" face at 1.01 to 1.04 s. No process was left, and every following prompt moved again (10 periods). So "frozen" in an idle check of 1 s only means that the ticker had already reached its deadline.

## Notes

1. Lost Ctrl-C at 0.02 s: 499 of 2472 (20 %), now mostly the key ignored during the handler. At 0.2 s: 0 of 738. The README describes it ("press it again"). The builder's 6 % comes from another script.
2. Hook cost and the earlier should-fix about a stale plugin copy after `source` (now in the README) were not part of this check.
3. Not checked: the builder's tests and the full suite, Python 3.9, real plugins and themes, Linux, other zsh versions, real terminal windows, and a real idle time of minutes instead of 1 s.

APPROVED
