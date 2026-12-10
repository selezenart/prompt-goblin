# Review: build round 3, T06 (`git diff build/round-2...build/round-3`, HEAD 5c6462c)

Verdict: **CHANGES NEEDED** (0 high, 1 medium, 3 low, 4 nit).

Scope: `src/prompt_goblin/cli.py`, `tests/test_cli_prompt.py`, `tests/test_hotpath.py`, `02_build/output/T06.md`.
Checked against design §2.1, §3.7, §5, §6 (output protocol), §7, §10, §15 (Q1/Q1b/Q3/Q5) and SOW rev. 2.2 §4-§8.

## What holds (verified by running it, not only by reading)

- The output protocol matches `hooks/zsh.sh:38` (`__goblin_set`): exactly `seg + "\n" + plain`, with no trailing newline, the escaped line first and the plain line second. On any failure stdout is empty, so both variables are emptied.
- Exit code: `main` returns 0 for every probe I ran: garbage, `--help`, `nonsense`, empty argv, a 5000-digit `--exit`, `--idle-s=1e400`, `--idle-s=nan`, non-UTF-8 bytes in argv (via surrogateescape) and a 200 KB `--w1`. `--w1=-rf`, `--w2=--x` and `--w1 -x` are read as values. w1 and w2 never reach stdout or state.json.
- Badge and mood rules are wired correctly through `mood.step`. I ran an end-to-end sequence in an isolated XDG dir:
  - sad, then sad age 1, then sad age 2, then ok on the 3rd `true` (AC2 decay).
  - Exit 130 leaves mood, age and counters untouched and shows no badge (Q5).
  - `w1=goblin` with exit 2 shows `[2]` but changes nothing (§5.4).
  - Idle >= threshold plus `make` shows snort and persists `happy`.
  - Idle plus exit 1 shows sad at once (Q3).
  - `--no-cmd` never writes state.
  - `--no-cmd --idle-s=<large>` shows sleepy without persisting it.
- Counters follow §7 (commands, fails, commits). Snort is never persisted.
- Hot path: for `prompt`, `sys.modules` contains no argparse, typing or other forbidden module. The test also asserts the stdout content, so a crash cannot make it pass by accident.
- `init`:
  - The baked idle value goes through `"%d" % int`, so config text can never reach the emitted script.
  - A string `idle_minutes` such as `"$(echo PWNED)"` is rejected by `state.read_config_cache`, and the default 600 is used.
  - A missing or corrupt cache also gives 600.
  - `__GOBLIN_PLACEMENT=${GOBLIN_PLACEMENT:-default}` is an assignment: the user's value is neither word-split nor run as a command.
- `GOBLIN_DEBUG=1` only adds a traceback on stderr. On failure, stdout stays empty.
- Tests use `tmp_path` XDG dirs via conftest and a temp cwd, so nothing touches the real home or repo. Full suite: 195 passed, 1 xfailed, 1 failed. The failure is the tester's untracked `tests/test_r3_zsh_real.py:100`: it expects one space where `zsh.sh:72` has two. That file is not part of this diff.

## Findings (most severe first)

1. **medium (should-fix)** `tests/test_hotpath.py:27-28`: the only hot-path case is a run that changes the mood (fresh state `ok`, then `--exit=1`, then `sad`).
   - Design §2.1 asks for two cases: a no-change run checked against the full forbidden list, and a mood-change run where only `.events`/`datetime` may be added.
   - T15 will add the lazy `events.append_event("mood", ...)` on `r.changed` (design §7). This exact run will then import `prompt_goblin.events` and `datetime`, which are both in `FORBIDDEN`, and the test will fail.
   - T15's brief says "`test_hotpath.py` still passes (owned by T06; run it, don't edit it)", so T15 cannot fix it.
   - The test also cannot prove the rule "events only when the mood changed" today.
   - Fix: make this case a no-change run (for example `--exit=0 --w1=ls` on fresh state, asserting line 2 is `(o . o)`). Add the second, mood-change case now with an allowance list (`prompt_goblin.events`, `datetime` and what they import), so T15 does not need to edit the file.

2. **low (should-fix)** `src/prompt_goblin/cli.py:80`: `int(round(float(idle_minutes) * 60))` has no upper bound, and `state._valid_config_value` accepts any finite positive number.
   - `idle_minutes = 1e307` overflows to `inf`, which raises `OverflowError`. `init` then prints nothing and the user silently gets no goblin.
   - `1e200` bakes a 200-digit `__GOBLIN_IDLE_S`, which zsh and bash arithmetic (T10 live sleepy) cannot hold.
   - Fix: clamp the value, for example `idle = min(max(1, ...), 7 * 24 * 3600)`, computed inside a try/except that falls back to 600. A bad cache value then never costs the whole hook.

3. **low** `src/prompt_goblin/cli.py:70-71`: when the reader closes the pipe early (`goblin prompt ... | true`), the write fails inside `main` and is caught. The unflushed buffer is then flushed again at interpreter shutdown, after `main` returned, and Python prints `Exception ignored while flushing sys.stdout: BrokenPipeError` to stderr.
   - Design §10 says `prompt` never writes anything to stderr. The hook sends stderr to /dev/null, so the impact is cosmetic.
   - Fix: in the `except` path of `main`, point stdout at devnull inside a try (`os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())`). This is the pattern the Python docs give for SIGPIPE.

4. **low** `tests/test_cli_prompt.py:91-97`: the garbage case `["prompt", "\xff", "--=", "-", "--exit=1e9999999999"]` only proves silence because its last token raises.
   - If `"\xff"`, `"--="` or `"-"` started to raise, the test would still pass.
   - `"\xff"` as a Python str is encoded as valid UTF-8 (`ÿ`), so non-UTF-8 argv is not tested at all.
   - Fix: give `--exit=1e9999999999` its own case. Add a case that passes bytes (`os.fsencode` or `b"--w1=\xff\xfe"`) with a valid `--exit=1` and asserts the normal two-line output. My probe shows both behave correctly today.

5. **nit** `src/prompt_goblin/cli.py:142-143`: with `GOBLIN_DEBUG=1`, `goblin --help` and every argparse usage error print a `SystemExit: 0` traceback, which looks like a crash to a developer. Fix: add `except SystemExit: pass` before the `BaseException` handler, or skip `_debug()` for `SystemExit`.

6. **nit** `src/prompt_goblin/cli.py:22-23`: a bool flag given with a value (`--rmrf=0`, `--no-cmd=false`) counts as set. The hook never sends that form. A one-line comment ("value ignored") or `if name in _BOOL_FLAGS and not eq` would make the intent explicit.

7. **nit** `src/prompt_goblin/cli.py:48`: `--exit=-1` or a 23-digit exit renders `[-1]` or `[99999999999999999999999]`. The hook only sends `$?` (0-255), so this is harmless. Optional guard: if the exit is outside `0 <= exit <= 255`, treat the call as a failure.

8. **nit** `src/prompt_goblin/cli.py:95-104`: `_stub(*_a, **_k)` adds nothing over `pass` or `return None`, and the one-line `def ...: _stub()` form breaks PEP 8 (E704). T11, T15 and T19 replace these stubs, so fix them only if you touch them anyway.

## Not findings (deliberately deferred, matches tasks.md)

- The lazy `mood` event on a persisted change (§7) belongs to T15, `config.refresh_cache()` in `init` to T19, and `bash.sh`/`bash-preexec.sh` to T09. `02_build/output/T06.md` records all three.
