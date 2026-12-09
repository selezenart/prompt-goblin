# Review: build round 2, fix round 1 (`git diff 352adb9..40c8e48`)

Verdict: **CHANGES NEEDED** (1 high, 0 medium, 3 low).

Format: file:line | severity | problem | fix

## New findings

- tests/test_r2_extra.py:43 + tests/shellpty.py:99 | high | `Session` spawns the shell in pytest's cwd, which is the repo root, and the test runs `git commit -m s3cr3tB --allow-empty` there. Every full test run adds a real empty commit to the checked-out branch. `352adb9..40c8e48` already contains **10** `s3cr3tB` commits (1ab427f … e47bd03), authored as `Artem Selezen <artemselezen@Mac.fritz.box>`. That identity is a hostname-derived author email, because HOME is a temp folder and git falls back to the system identity. Disclosure: my own full-suite run in the previous review round probably made one of them. These commits would be pushed with the branch, and they leak the local hostname. | Give `Session` a `cwd` parameter (default `self.tmp`) and pass it to `pexpect.spawn(..., cwd=...)`. Run the git lines inside a temp repo created with `git init`, or stub `git`. The owner then removes the 10 empty commits from build/round-2, for example with `git rebase --onto 352adb9 e47bd03` before pushing. Agents must not rewrite history without the owner's OK.
- 02_build/output/T07.md | low | The brief points to a "Fix round 1" section, but it is in neither the commit nor the working tree. The skips (SHA pinning, the events race-test nit, unifying the default lists) and the Q1b change therefore have no written reason in the build notes. | Add the "Fix round 1" section listing each earlier finding as fixed or skipped, with the reason.
- tests/test_r2_extra.py:33-34 | low | `test_ci_workflow_details` requires `"/bin/bash"` in ci.yml. Since the macOS step was removed, that string appears only in the TODO comment, so the test passes on a comment and would fail if someone tidies the comment. | Drop `/bin/bash` from the required keys until T09 adds the real step.
- README / known gaps (T18) | low | Under Q1b, commands run by path (`./a.out`, `./minishell`) send an empty w1 and log `name: null`. `/usr/bin/x` and `~/bin/x` are fine only when `x` is also on PATH, because the path is stripped before the check. I find this acceptable: the mood still works (exit 0 gives ok, non-zero gives sad, 139 gives panic, rm -rf still detected), and leaking a private binary name is worse than losing it. Users should still be told. | Add "commands run by path are logged as `name: null`" to the README known gaps.

## Earlier findings: status

| # | Finding | Status |
|---|---|---|
| 1 | zsh options / ksharrays argv leak (medium) | **Fixed.** Every function has `emulate -L zsh`. In precmd it comes after `local ec=$?`. `--w1=`/`--w2=` are quoted. New pty tests run with `ksharrays shwordsplit globsubst nounset`, and the user's options are confirmed unchanged afterwards. |
| 2 | Glob/`=` password leak (low, owner) | **Fixed by owner decision Q1b** (SOW rev. 2.2, design §15). `__goblin_known` checks commands/aliases/functions/builtins/galiases/reswords with no fork, and the 127 backstop stays. Tests cover `hunter2*`, `pa?ss`, `pw[1`, `=secret` and known words. |
| 3 | Empty Enter does not update the idle clock | **Fixed** (`__goblin_last` set on the empty-Enter branch, with a test). |
| 4 | Top-level `return` in eval'd text | **Fixed** (whole body is one `if … fi`). |
| 5 | Duplicate `_ensure_dir` | **Fixed** (`state.ensure_private_dir`; no import cycle: state→mood, and mood imports nothing). |
| 6 | `typing` import in gitinfo | **Fixed** (removed; the annotations are strings and never evaluated). |
| 7 | `log.showSignature` | **Fixed** (`-c log.showSignature=false … --no-show-signature`). |
| 8 | Temp-name collision | **Fixed** (random suffix). |
| 9 | `Cfg.from_dict` NaN/inf/<=0 | **Fixed** (`_num` rejects them; `int(...) or 3` guards fractional decay). |
| 10 | Duplicated mood/default lists | **Partly fixed** (`state._MOODS` derived from `mood.MOODS`). Unifying the default happy/alias lists was skipped (accepted, low), but the reason is not in the notes yet. |
| 11 | macOS bash CI step | **Fixed** (removed, with a TODO for T09 to use `GOBLIN_TEST_BASH=/bin/bash`). |
| 12 | Actions not pinned by SHA | **Skipped** (accepted, low). |
| T1 | test_gitinfo read the real `~/.gitconfig` | **Fixed** (HOME, GIT_CONFIG_GLOBAL and GIT_CONFIG_NOSYSTEM are patched). |
| T2 | Trim race test barely races | **Skipped** (accepted, nit). |
| T3/T4 | Dead `.replace`, `rm -rf /…` | **Fixed**. |

## Checked and OK in the fix diff

- `__goblin_known`: the `(e)` subscripts stop the word from being treated as a pattern. The `reswords` `(ie)` index test is correct. An empty w1 returns 1. If zsh/parameter were missing, every check would be 0 and the hook would send no words, which is the safe direction.
- The hostile-option rc runs before the hook. The top-level `if` body (typeset/export) stays safe under `nounset`/`ksharrays`, and the tests pass.
- Python fixes keep the hot-path import rule: events→state→mood are all allowed, and nothing forbidden was added. 3.9 syntax holds.
- Tests I ran, which exclude `test_r2_extra.py` so they do not commit again: 129 passed.
