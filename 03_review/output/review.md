# Review: build round 3, fix round 1 (`git diff 5c6462c..9564826`)

Verdict: **APPROVED** (0 high, 0 medium, 3 low, 1 nit open).

Scope: `src/prompt_goblin/cli.py`, `tests/test_hotpath.py`, `tests/test_cli_prompt.py`, the new `tests/test_r3_zsh_real.py`, and `02_build/output/T06.md` "Fix round 1".
Full suite: 209 passed, 1 xfailed. HEAD did not move (95648260).

## Previous findings

| # | Was | Status |
|---|---|---|
| 1 | medium: the hot-path test had only a mood-change case | **Fixed.** The no-change case (`--exit=0 --w1=ls`) uses the strict list. The mood-change case allows only `prompt_goblin.events`, `datetime` and `_datetime`. `events.py` imports `datetime` lazily (line 27) and `fcntl`/`tempfile` only inside trim (lines 91-92), so T15's lazy import will pass, while a top-level `fcntl`/`tempfile` would still be caught. The implementer's red check (temporarily adding `import argparse`/`typing`) is plausible: both cases assert the stdout content, so neither can pass by accident. |
| 2 | low: idle overflow in `init` | **Fixed, but the fix adds a new low.** `_idle_seconds` never raises, and 1e307, 1e200, inf and nan all give 600. See finding A. |
| 3 | low: BrokenPipe written to stderr at shutdown | **Fixed.** `main` flushes inside the try and calls `os.dup2`s devnull onto fd 1 on BrokenPipeError. `test_closed_stdout_no_stderr` closes the reader before the child writes, so it exercises the real path. |
| 4 | low: the garbage test masked other tokens, and its argv was not really non-UTF-8 | **Fixed.** Each hostile token now runs next to a valid `--exit=1` and must produce the normal output. `test_non_utf8_argv_bytes` passes real bytes. |
| 5 | nit: debug traceback on SystemExit | **Fixed.** |
| 6-8 | nits: `--rmrf=0` counted as set, negative or huge exit badge, stub style | **Skipped. The reasons hold.** The hook only sends bare `--rmrf` and `$?` (0-255), and T11/T15/T19 own and replace the stubs. |

## Isolation of `tests/test_r3_zsh_real.py`

- **Isolated:** `shellpty.base_env` sets HOME, XDG_STATE/CONFIG/DATA_HOME, USELESS_FRIENDS_EVENTS and `GIT_CEILING_DIRECTORIES=tmp`, with `GIT_CONFIG_NOSYSTEM=1` and `GIT_CONFIG_GLOBAL=/dev/null`. ZDOTDIR points to `tmp/zdot`, zsh starts with `-d` so no global rc files load, and cwd is `tmp/work`. `git commit -m s3cr3tmsg` therefore cannot reach the real repo, and conftest also guards HEAD. The two direct `subprocess.run` cases override the XDG paths, and the real HOME is never written because state goes to XDG.
- **Uses the real CLI:** `.venv/bin/goblin` is an editable install of `src/`, so these tests run the code under review, not a stub.
- **Can fail:** AC2 sad on the next prompt, empty-Enter making no goblin call (wrapper argv log), AC8 argv leak (asserts that the log is non-empty and contains `--w1=echo`, so it cannot pass with an empty log), and AC7 state recreation all assert concrete values. There are two exceptions, see findings B and C.

## Findings (most severe first)

A. **low (should-fix)** `src/prompt_goblin/cli.py:78`: `minutes > 1440` falls back to 600 s instead of clamping, and nothing else applies that limit. `mood.Cfg.from_dict` (mood.py:44) still uses the full value. With `idle_minutes = 2000`, the baked `__GOBLIN_IDLE_S` is 600 (live sleepy after 10 min, once T10 reads it), but the engine's snort threshold is 120000 s. The shell and the engine then disagree, silently. Design §6 says `round(idle_minutes*60), min 1` with no maximum, and SOW §7 sets no maximum either. Fix: clamp to the cap (`min(minutes, 1440)`) instead of resetting to the default, and apply the same cap in `mood.Cfg.from_dict` (or in `state._valid_config_value`) so both sides agree. Alternatively, raise the cap above any realistic value and document it. No effect today, because `zsh.sh` does not read `__GOBLIN_IDLE_S` yet.

B. **low** `tests/test_r3_zsh_real.py:165-172` (`test_ac8_ps_during_long_command`): the hook runs `goblin` only in precmd, so 0.8 s into `sleep 3` there is normally no goblin process to inspect. `gob` is then empty, and `not any(...)` passes no matter what. The argv-log test above (lines 150-162) already covers AC8 properly. Fix: assert that `gob` is non-empty (for example, make the wrapper sleep so a `record` is alive during the `ps` call), or delete the test.

C. **low** `tests/test_r3_zsh_real.py:110-120` (`test_ac2_decay_back_to_ok`): the loop stops at the first `0|(o . o)`, so it still passes if decay is broken and sad clears on the first `true`. AC2 requires sad on the trigger prompt and the next 2 prompts, then ok on the 3rd `true`. Fix: run exactly 3 `true`s and assert that `seen == ["0|(; _ ;)", "0|(; _ ;)", "0|(o . o)"]`.

D. **nit** `tests/test_r3_zsh_real.py:45-67, 126, 129, 132`: dead code. Unused: `real_session` (with its unused `_S` class and `s = None`), `_env_path`, the `tmpbin` fixture, and the locals `before_state`, `seg` and `n`. Delete them.
