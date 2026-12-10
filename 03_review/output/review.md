# Review: build round 8 (T19 config refresh, `goblin status`, `goblin doctor`)

Diff: `git diff main...build/round-8`. References: T19 in tasks.md (with the round 7 carry-over), design.md §2.1, §5.3, §10, R2/R4, §15; SOW rev. 2.2 §4, §5.3, §7, §8, §9. Task note: 02_build/output/T19.md. I did not run any tests (the tester runs in parallel). Line numbers point into the `build/round-8` tree.

## Verdict: CHANGES NEEDED

0 blockers, 2 should-fix (1 medium, 1 low), 6 nits.

## Findings

1. **should-fix (medium)**: `src/prompt_goblin/cli.py:387-396` (`_chk_tmout`). This check cannot see the case it exists for (design R4: "doctor warns when TMOUT != `__GOBLIN_IDLE_S`"). `doctor` is a child process, so it only sees variables that were exported. In zsh, the hook sets `typeset -g TMOUT=$__GOBLIN_IDLE_S` (zsh.sh:102), and a user's `TMOUT=60` in .zshrc is also normally not exported. In the real R4 case (the user sets TMOUT after the eval, so our TRAPALRM swallows it), doctor prints `ok tmout TMOUT not exported`, which is a false ok. On bash the hook never uses TMOUT (bash.sh does not set it). An exported TMOUT there is bash's own auto-logout, so the advice "differs from baked idle … put the eval line last" is wrong for bash. The "baked idle" also comes from the cache (`cli.py:437`), not from the value this shell baked at init. The only test (`test_doctor_tmout_mismatch_warns`) injects an exported TMOUT, so it never covers the real case.
   Fix, either way:
   - (a) Have the hooks export what doctor needs at init, for example `GOBLIN_IDLE_S` plus a `GOBLIN_LIVE_SLEEP=1|0` flag. This is a zsh.sh/bash.sh change, so it needs an owner for those files.
   - (b) Keep the check in cli.py and make it honest:
     - When TMOUT is not exported, print `warn`/`ok` with "only an exported TMOUT is visible; in your shell `echo $TMOUT` should print <idle>".
     - On bash, compare nothing and say an exported TMOUT is bash's auto-logout.

   Add a test for the not-exported case.

2. **should-fix (low)**: `src/prompt_goblin/cli.py:201` (`_force_and_save`, used by pet/feed/sleep). This still reads `state.read_config_cache()` without a refresh, so `events = false` in config.toml is not honoured for `mood` events from `goblin pet|feed|sleep`. That happens when config.toml was edited outside this shell (GUI editor, another terminal) and no `record` has run in this shell since. This is the same privacy switch the round 7 carry-over was about. `pet/feed/sleep` are not on the hot path. Fix: use `_refreshed_config(state).get("events", True)`, and add one end-to-end test: write `events = false` to config.toml, run `goblin pet`, and check that no log exists.

3. **nit**: `src/prompt_goblin/cli.py:243` (`cmd_status`). `ts` goes through `%s` exactly as stored. `read_recent` checks `v`, `source`, `event` and the type of `data`, but not `ts`. A log line holding `"ts":"\u001b]…"` therefore writes raw terminal escapes to the user's tty. `data` is safe because `json.dumps` escapes control characters. Fix: print `ts` only when it is a `str` with no control characters, or pass it through `json.dumps` too.

4. **nit**: `src/prompt_goblin/cli.py:280`. The fail hint always says ``eval "$(goblin init zsh)"``, even for bash users. Fix: pick `bash` or `zsh` from `$SHELL`'s basename, or name both.

5. **nit**: `src/prompt_goblin/cli.py:450`. When a check raises, for example `subprocess.TimeoutExpired` from the timing run (`timeout=10` at :418), the line printed is `warn  check  check could not run`. The check's name is lost. Fix: carry the name next to each callable, `[("timing", _chk_timing), …]`, and print `warn  timing  could not run`.

6. **nit**: `src/prompt_goblin/cli.py:423`. `p50` uses the hard-coded indices `times[9]`/`times[10]`, which are tied to `_DOCTOR_RUNS = 20`. Fix: compute the indices from `len(times)`, or use `statistics.median(times)`.

7. **nit**: `src/prompt_goblin/cli.py:316`. When neither file exists, the output is `0 of 2 present, writable, 0600`, which claims modes for files that are not there. Fix: when `found == 0`, print "none yet (made on first prompt)".

8. **nit**: `src/prompt_goblin/config.py:158` together with `tests/test_record.py:85-87`, `tests/test_acceptance_events.py:251` and `tests/test_acceptance_hooks.py:62`. These tests still hand-write a *full* cache with no `source` key. It only counts as current because `raw.get("source")` (None) equals the stamp of a missing config.toml (None). That is a hidden coupling: if anyone tightens `_cache_current` to require `"source" in raw`, those tests silently test defaults. Fix: either document in `_cache_current` that a sourceless full cache means "no config.toml", or make the helpers write config.toml (the pattern `test_init_zsh` now uses).

## Focus questions answered

- **Is the cache always derived from config.toml?** Yes.
  - `refresh_cache` rebuilds whenever the cache is missing, unparsable, `v != 1`, has a `source` stamp (mtime_ns + size) that differs from config.toml's, or has any invalid or missing key.
  - A missing config.toml gives stamp `None` and the defaults.
  - A config.toml that is corrupt or unreadable gives the defaults, stamped, so it is not re-parsed on every record.
  - A file edited while shells are open is picked up by the next `record`. `init` only bakes idle at shell start (expected).
  - `state.write_config_cache` swallows write errors and `refresh_cache` still returns the freshly parsed cfg, so a read-only state dir cannot leave `record` on a stale `events=true`.
- **Can `init` or `record` now raise or print?** No.
  - Every step in `refresh_cache` (`_stamp`, `_read_json`, `load_config`, `write_config_cache`) catches its own errors, and `_refreshed_config` catches the rest.
  - `_debug()` prints only with `GOBLIN_DEBUG=1` (design §10).
  - `prompt` still never imports config: `_refreshed_config` imports it lazily and is called only from init and record.
- **The `test_init_zsh` change is the right fix, not a hidden regression.** The old test wrote a partial cache (`{"v":1,"idle_minutes":0.5}`), which only worked while init trusted the cache as the source. Design §5.3 makes config.toml the source and the cache a compiled artifact. Users never write the cache, and the round 3 AC7 test needs init to rebuild a missing cache. Other tests that use `state.write_config_cache` write full caches with no config.toml, so they are still treated as current (see nit 8). `test_cli_prompt.py:119` writes a cache only for `prompt`, which never refreshes, so it is unaffected.
- **`status`.** It is read-only (`load_state`, `read_recent` and the path helpers create nothing), exits 0, and survives garbage files. It shows only stored data: mood, counters, the last 5 events as logged, and the paths. Commit messages appear only if they were logged, which is what `log_commit_messages` controls. The only issue is nit 3.
- **`doctor`.**
  - **Checks:** all the T19 checks are there: hook, hook-shell, state-dir/state-files/events-file (writability plus 0700/0600), config, python, shell, bash-preexec (only for bash, version from the vendored header), tmout, and timing. The output format is `ok|warn|fail  <check>  <detail>`, and doctor exits 0.
  - **Timing run:** it uses a `tempfile.TemporaryDirectory` for `XDG_STATE_HOME`, `XDG_CONFIG_HOME` and `XDG_DATA_HOME`, plus `USELESS_FRIENDS_EVENTS` and the cwd, so the user's real dirs are untouched.
  - **Read-only:** the mode checks use `os.stat`/`os.access` only, with no chmod and no makedirs. The config check parses but never writes the cache.
  - **No secrets:** doctor prints no command lines and no commit messages.
  - **Missing hook env:** two `fail` lines.
  - **bash vs zsh:** bash-preexec appears only for bash.
  - **Gap:** TMOUT, see finding 1.
- **Tests.**
  - **Both switch tests can fail.** The events test writes `events = false`, then `= true`, and the size differs, so the stamp changes. With no pre-existing cache, a non-refreshing `record` would use the default `True` and fail. The `log_commit_messages` test fails if the message is logged. T19.md reports that both went red with the refresh removed.
  - **`test_doctor_timing_leaves_real_state_alone_and_prints_no_secrets` can fail.** It snapshots mtime and size of everything under the isolated XDG root. A timing run against the real state would rewrite `state.json` (mood happy, then decay) and change the snapshot.
  - **Isolation:** the conftest autouse fixture points every XDG path and the log at tmp_path, the `run` fixture strips the GOBLIN_*/TMOUT env, and the cwd is a temp dir. No test reaches the real home or the repo.
