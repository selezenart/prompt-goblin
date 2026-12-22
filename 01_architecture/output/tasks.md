# prompt-goblin: tasks (SOW rev. 2, milestones 1–4)

Read `design.md` first. Section refs like "design §6.1" point into it.

**Common setup** (every task, from the repo root, after T01 exists):
`python3 -m venv .venv && . .venv/bin/activate && python3 -m pip install -e '.[dev]'`
All acceptance commands assume that venv is active.

**Rules:**
- A task edits only the files it OWNS. A task that needs a change in another file writes it as a request in its note.
- Each task leaves a note in `02_build/output/Tnn.md`: what was done, test output summary, open points.
- Hook tests skip cleanly (`pytest.skip`) when `zsh`/`bash` or `pexpect` is missing. They never fail for that reason.
- Python: 3.9 syntax, 3.8-safe APIs, `from __future__ import annotations` (design §2).

---

## Milestone 1: mood engine, `goblin prompt`, zsh hook, timing gate

### T01 Scaffold the package (S)
- Goal: an installable package with an empty `__init__.py`, the entry point `goblin = prompt_goblin.cli:main`, package-data `hooks/*.sh`, extras `dev = ["pytest", "pexpect"]`, `requires-python >= 3.9` and pytest `pythonpath = ["src"]`. The LICENSE is MIT. A placeholder `cli.py` has `main()` that returns 0.
- Owns: `pyproject.toml`, `src/prompt_goblin/__init__.py`, `src/prompt_goblin/cli.py` (placeholder), `src/prompt_goblin/hooks/.gitkeep`, `LICENSE`, `.gitignore`, `tests/conftest.py`.
- `conftest.py` provides an autouse fixture that points `XDG_STATE_HOME`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME` and `USELESS_FRIENDS_EVENTS` at `tmp_path`, so tests never touch the real home.
- Depends on: none. parallel: yes
- Acceptance: `python3 -m pip install -e '.[dev]' && goblin; echo "exit=$?"` prints only `exit=0`, and `python3 -m pytest -q` exits 0 or 5 (no tests yet).

### T02 Environment check on a 42 machine (S, needs-owner: yes)
- Goal: record the facts the design depends on. Collect the output of `python3 --version`, `zsh --version`, `bash --version`, `pipx --version || python3 -m pip --version`, `df -T ~ || stat -f ~` (NFS?), `echo $TMOUT`, `grep -n TMOUT /etc/zshrc /etc/zsh/* 2>/dev/null`, and `git --version`.
- Owns: `02_build/output/T02-env.md`.
- Depends on: none. parallel: yes
- Acceptance: the file exists and answers Q2 (Python minimum). If Python is < 3.9, the owner decides on `requires-python`.

### T03 Mood engine (M)
- Goal: `mood.py` exactly as in design §3.1 and §5. It is pure, with no imports besides builtins/`__future__`.
- Owns: `src/prompt_goblin/mood.py`, `tests/test_mood.py`.
- Tests must cover: every row of the mood table; precedence combinations (rm -rf + exit 0 → panic, failed git commit → sad, norminette 0 → happy, 139 → panic, 127 → sad, 137 → sad); signal exits 130/146/148 (no change, no decay, no badge); decay with decay=3 (sad visible on 3 prompts, 4th prompt… exactly per §5.2) and re-trigger resetting the age; `--no-cmd` idle → sleepy display, nothing persisted; snort after the idle gap and after a persisted sleepy only when the classified mood is ok/happy/love (command mood persisted), while panic/sad after idle display at once with no later snort (Q3); exit 127 with empty w1 → sad (Q1); the `goblin` neutral rule; commit aliases and `git push`; badge with `show_exit_badge` false.
- Depends on: T01. parallel: yes (with T04, T05)
- Acceptance: `python3 -m pytest tests/test_mood.py -q` passes, and `python3 -I -c "import sys; sys.path.insert(0,'src'); import prompt_goblin.mood; print('typing' in sys.modules, 'dataclasses' in sys.modules)"` prints `False False`.

### T04 Faces and rendering (S)
- Goal: `faces.py` per design §3.2. Faces from the SOW §4 table, colours, pet/feed lines, zsh/bash wrapping and escaping, and `render_plain`.
- Owns: `src/prompt_goblin/faces.py`, `tests/test_faces.py`.
- Tests: the exact output for each mood in zsh and in bash, with and without colour; badge placement; `%` doubled in zsh; `\ $ `` ` `` escaped in bash; an unknown mood falls back to `ok`.
- Depends on: T01. parallel: yes
- Acceptance: `python3 -m pytest tests/test_faces.py -q`

### T05 State and config cache I/O (M)
- Goal: `state.py` per design §3.3 and §4.1–4.2. Includes `DEFAULT_CONFIG`/`DEFAULT_STATE`, the XDG paths (relative values ignored), 0700 folders, atomic writes without `tempfile`, and reads that never raise.
- Owns: `src/prompt_goblin/state.py`, `tests/test_state.py`.
- Tests: missing, corrupt, wrong-type and future-`v` files → defaults; the atomic write leaves no temp file behind; folder mode 0700 and file mode 0600; a cache key with a bad type falls back to the default for that key; two processes saving concurrently produce valid JSON.
- Depends on: T01. parallel: yes
- Acceptance: `python3 -m pytest tests/test_state.py -q`

### T06 CLI: fast `prompt` path, `init`, catch-all (M)
- Goal: `cli.py` per design §3.7, §7 and §10; `main` dispatches `prompt` with no argparse import; `init zsh|bash` emits the baked header, then for bash the guarded `bash-preexec.sh` (if the file exists) + `bash.sh`, for zsh `zsh.sh`; `init` reads idle_minutes from `state.read_config_cache()`; Other subcommands exist as argparse stubs that return 0; `GOBLIN_DEBUG` works.
- Owns: `src/prompt_goblin/cli.py`, `tests/test_cli_prompt.py`, `tests/test_hotpath.py`.
- Tests: `prompt` output is two lines (escaped segment, then plain segment, design §6 output protocol) for sad/[1], ok, `--no-cmd`, `--shell=bash`; state is updated, and a corrupt state still prints a segment; garbage arguments → empty output and exit 0; `w1` starting with `-` is handled; the hot-path module rule (design §2.1) holds in a fresh `python3 -I` process.
- Depends on: T03, T04, T05. parallel: yes (with T07)
- Acceptance: `python3 -m pytest tests/test_cli_prompt.py tests/test_hotpath.py -q` passes, and `goblin prompt --shell=zsh --exit=1 --w1=false --w2= --idle-s=0` prints `[1]` and the sad face on line 1 and `[1] (; _ ;)` with no escapes on line 2.

### T07 zsh hook (core) + pty test helper (L)
- Goal: `hooks/zsh.sh` per design §6.1, **without** the TMOUT/TRAPALRM block (that is T10): word split, rm scan, preexec/precmd, empty Enter, first prompt `--no-cmd`, placement, `return $ec`, `__goblin_set` + exported `GOBLIN_SEGMENT_PLAIN` (Q6), empty w1/w2 on exit 127 (Q1).
- Also `tests/shellpty.py`, a pexpect helper: spawns `zsh -i` with a temp `ZDOTDIR`, or `bash --rcfile <tmp> -i`; takes a fixed PS1 marker; accepts a "probe" user precmd/PROMPT_COMMAND that appends `$?` and `$GOBLIN_SEGMENT` to a file; installs a stub `goblin` on PATH that logs argv and prints a fixed two-line segment (escaped, plain).
- Owns: `src/prompt_goblin/hooks/zsh.sh`, `tests/shellpty.py`, `tests/stub_goblin.sh`, `tests/test_hook_zsh.py`, `tests/test_words_zsh.py`.
- Tests: `test_words_zsh.py` sources the script with the stub and calls `__goblin_split` non-interactively for the rm/word table in design §6.3, including sudo/env/VAR=x skipping and w2 only for git commit|push; `test_hook_zsh.py` (pty) checks: the segment is set on the first prompt, `false` sends `--exit=1`, and the probe sees `$?`=1 after our precmd, empty Enter makes no goblin call, an existing user precmd/preexec still runs, the RPROMPT prefix is not duplicated after 5 prompts, `GOBLIN_PLACEMENT=none` leaves RPROMPT alone, no `setopt` changes (`setopt` output is the same before and after), argv privacy (`echo s3cr3t-arg && false` → `s3cr3t` never in the stub log), with `goblin` missing from PATH, init output defines nothing; `GOBLIN_SEGMENT_PLAIN` is exported (visible to `env` in a child) and holds line 2; typing `hunter2xyz` (exit 127) → stub log has `--w1=` and `--w2=` empty and never `hunter2xyz`.
- Depends on: T01 (tests use the stub, not the real CLI). parallel: yes (with T06)
- Acceptance: `python3 -m pytest tests/test_words_zsh.py tests/test_hook_zsh.py -q`

### T08 Timing gate (S, needs-owner: yes) — go/no-go for M2
- Owner decision 2026-12-10: deferred. Round 5 starts before T08 runs. If T08 later says NO-GO, T08b reworks the prompt path on top of round 5. Local dev-Mac measure for reference: p95 23.8 ms (02_build/output/T06.md).
- Goal: `tests/test_timing.py`, skipped unless `GOBLIN_TIMING=1`. It finds the installed `goblin` with `shutil.which` and runs it 5× warm-up then 20× with `--exit=1 --w1=false` in a temp XDG state. It asserts p95 < 50 ms and prints p50/p95.
- Owner: runs it on a 42 machine after `pipx install .` (home on NFS), plus `python3 -X importtime -c "import prompt_goblin.cli" 2> 02_build/output/T08-importtime.txt`. Records the numbers and the verdict in the note.
- Owns: `tests/test_timing.py`, `02_build/output/T08-timing.md`.
- Depends on: T06, T07. parallel: no (gate)
- Acceptance: `GOBLIN_TIMING=1 python3 -m pytest tests/test_timing.py -q -s` on the 42 machine. The note says GO (p95 < 50 ms) or NO-GO. NO-GO → T08b below, before M2.

### T08b Fallback design (M, only if T08 = NO-GO)
- Goal: design §11.
- Owns: `cli.py`, `hooks/zsh.sh`, the related tests.
- Acceptance: the T06/T07 tests are updated for the one-prompt lag and pass, and T08 is re-run with GO.

## Milestone 2: bash hook, `record`, pet/feed/sleep, idle

### T09 bash hook + vendored bash-preexec (L)
- Goal: `hooks/bash.sh` per design §6.2, plus a vendored, pinned bash-preexec release >= 0.5.0 (header comment with version + source URL). The bash-preexec MIT notice is appended to LICENSE.
- Also (Q1b): keep w1/w2 only when `type -t -- "$w1"` is non-empty (bash 3.2 safe, no subprocess); tests: mistyped secret with `*?[` and an unknown word both send empty w1. Restore a real macOS `/bin/bash` 3.2 CI step in ci.yml with `GOBLIN_TEST_BASH=/bin/bash` (ci.yml is owned here too).
- Owns: `.github/workflows/ci.yml`, `src/prompt_goblin/hooks/bash.sh`, `src/prompt_goblin/hooks/bash-preexec.sh`, `LICENSE`, `tests/test_words_bash.py`, `tests/test_hook_bash.py`.
- Tests: the same word/rm table as T07, run under `bash` (and `/bin/bash` 3.2 on macOS when present). The pty tests are the T07 list plus: the user's PROMPT_COMMAND string still runs; the array form still runs (skip if bash < 5.1); the user's own bash-preexec loaded first is not re-sourced; the PS1 prefix is not duplicated when a venv-style prefix is added in front; no "Done"/job lines in the output; bash snort: with a stub that logs `--idle-s`, the value is >= the gap; `GOBLIN_SEGMENT_PLAIN` exported; exit 127 sends empty w1/w2 (Q1), also under bash 3.2.
- Depends on: T07 (`shellpty.py`, stub). parallel: yes (with T10, T11)
- Acceptance: `python3 -m pytest tests/test_words_bash.py tests/test_hook_bash.py -q`, and on macOS also `GOBLIN_TEST_BASH=/bin/bash python3 -m pytest tests/test_hook_bash.py -q`

### T10 zsh live sleep (TMOUT / TRAPALRM) (M)
- Idle clamp carry-over moved to T16 (cache compile clamps it).
- Goal: add the live-sleep block of design §6.1 to `zsh.sh`: detection of the user's TMOUT/TRAPALRM/`trap ALRM`, an idempotent trap, `zle reset-prompt`, and a return value of 0.
- Owns: `src/prompt_goblin/hooks/zsh.sh`, `tests/test_hook_zsh_idle.py`.
- Tests (pty, stub with `__GOBLIN_IDLE_S=2`): sleepy appears with no keypress (both `GOBLIN_SEGMENT` and `GOBLIN_SEGMENT_PLAIN` updated via `__goblin_set`); the next command's `--idle-s` is >= 2; `sleep 4` typed right after a prompt gives idle-s < 2 (time inside a command does not count); a user TMOUT or TRAPALRM set before the eval → our trap is not installed and their trap still fires; no shell exit on TMOUT.
- Depends on: T07. parallel: yes (with T09, T11)
- Acceptance: `python3 -m pytest tests/test_hook_zsh_idle.py tests/test_hook_zsh.py -q`

### T11 CLI: `record` entry (silent), `pet`, `feed`, `sleep` (M)
- Goal: `record` is an argparse subcommand that parses `--exit --w1 --w2 --duration` and calls a `_record(opts)` that is a no-op until T15. It is fully silent; `pet`/`feed` → `mood.force("love")`, save state, print a cute line; `sleep` → `force("sleepy")`; `prompt` applies the `goblin` neutral rule and the counters (design §7).
- Owns: `src/prompt_goblin/cli.py`, `tests/test_cli_commands.py`.
- Tests: `record` with any argv (including garbage) prints nothing and exits 0; pet → state love with age 0, and the next `prompt --w1=goblin` still shows love; sleep → next `--no-cmd` sleepy; the next real command → snort, then the command mood.
- Depends on: T06. parallel: yes (with T09, T10)
- Acceptance: `python3 -m pytest tests/test_cli_commands.py tests/test_cli_prompt.py tests/test_hotpath.py -q`

### T12 M2 end-to-end hook tests with the real CLI (M)
- Goal: pty tests that use the installed real `goblin` (no stub) in both shells.
- Owns: `tests/test_acceptance_hooks.py`.
- Tests: AC1: a fresh tmp venv gets `pip install <repo>`; a shell with an rc containing `eval "$(goblin init X)"` shows a face; AC2: `false` → sad + `[1]` on the next prompt; Q3: after an idle gap `false` shows sad at once (no snort), `true` shows snort; `true`×3 → ok on the 3rd; empty Enter changes nothing; AC5 bash snort: `idle_minutes = 0.05` written straight into the cache via `state.write_config_cache`.
- Depends on: T09, T10, T11. parallel: no
- Acceptance: `python3 -m pytest tests/test_acceptance_hooks.py -q`

## Milestone 3: shared event log, commit and norminette detection

### T13 Events writer (M)
- Goal: `events.py` per design §3.5, §4.3 and §9.
- Owns: `src/prompt_goblin/events.py`, `tests/test_events.py`.
- Tests: line format (keys, compact, `ts` with offset); `USELESS_FRIENDS_EVENTS` overrides the path; 4095-byte cap with message truncation on a multibyte boundary; oversize non-message → dropped; folder 0700 / file 0600, including fchmod of a loose existing file; `test_parallel_appenders` (2 processes × 500 lines, every line parses, count = 1000); trim: a > 1 MB file → exactly the last 2000 lines; a busy lock (held by another process) → skip; trim while appenders run → the file stays valid JSONL; `read_recent` skips malformed lines, `v: 2` lines and foreign sources.
- Depends on: T01. parallel: yes (with T14)
- Acceptance: `python3 -m pytest tests/test_events.py -q`

### T14 Commit detection (S)
- Goal: `gitinfo.py` per design §3.6 and §8.
- Owns: `src/prompt_goblin/gitinfo.py`, `tests/test_gitinfo.py`.
- Tests (tmp git repos; skip if no git): normal commit → repo/branch/hash (7+ hex)/subject; detached HEAD → `"HEAD"`; `--amend` → new hash; a non-repo folder → None; `git` missing from PATH → None; `is_commit` for `git commit`, aliases, non-zero exit and `git status`.
- Depends on: T01. parallel: yes (with T13)
- Acceptance: `python3 -m pytest tests/test_gitinfo.py -q`

### T15 Wire `record` and mood events (M)
- Goal: `_record` per design §8 (command, norminette, commit, `log_commit_messages`, `events=false`, maybe_trim). `prompt` appends a `mood` event on a persisted change (lazy import). pet/feed/sleep emit mood events and may trim.
- Owns: `src/prompt_goblin/cli.py`, `tests/test_record.py`, `tests/test_acceptance_events.py`.
- Tests: `test_record.py`: events written per case; `command.name` is null for exit 127 (Q1); a signal exit (130) still writes a command event but no mood event (Q5); no mood event for display-only snort/sleepy (Q4); message null when disabled; nothing when `events=false`; record never creates state.json; `test_hotpath.py` still passes (owned by T06; run it, don't edit it); `test_acceptance_events.py` (pty, real CLI, both shells): AC3: a stub `norminette` on PATH exits 1 → panic + an event with `errors:null`, AC4: `git commit -m x` in a tmp repo → love + a commit event, a nonexistent command (exit 127) → `name:null` and its word nowhere in the log, AC6: two shells commit at the same time → 2 whole lines.
- Depends on: T11, T12, T13, T14. parallel: no
- Acceptance: `python3 -m pytest tests/test_record.py tests/test_acceptance_events.py tests/test_hotpath.py -q`

## Milestone 4: config + cache, doctor/status, tests, CI, README

### T16 Config parser and cache compile (M)
- Carried over from round 3 review (low, moved here from T10): clamp `idle_minutes` when compiling the cache (finite, > 0, <= 1440, else the default), so `cli.py` and `mood.Cfg.from_dict` read the same value. Test it.
- Goal: `config.py` per design §3.4 and §4.2.
- Owns: `src/prompt_goblin/config.py`, `tests/test_config.py`.
- Tests: the SOW §9 example parses the same with tomllib and with the fallback (force the fallback via monkeypatch); comments, `#` inside strings, floats, bad lines → defaults; unknown keys ignored; validation per key; `refresh_cache` rewrites only when `(mtime_ns,size)` changed, writes defaults when config.toml is missing, and repairs a corrupt cache.
- Depends on: T05. parallel: yes (with T17, T18)
- Acceptance: `python3 -m pytest tests/test_config.py -q`

### T17 CI workflow (S)
- Goal: GitHub Actions with a matrix of {ubuntu-latest, macos-latest} × Python {3.9, 3.12}. Ubuntu runs `sudo apt-get install -y zsh`. Steps: install `.[dev]`, then `python3 -m pytest -q`. The timing test stays skipped (no `GOBLIN_TIMING`). On macOS, also run the bash hook tests with `/bin/bash` (3.2).
- Owns: `.github/workflows/ci.yml`.
- Depends on: T01. parallel: yes
- Acceptance: `python3 -c "t=open('.github/workflows/ci.yml').read(); assert all(k in t for k in ('ubuntu-latest','macos-latest','zsh','3.9','pytest'))"` exits 0.
- Changed 2026-12-11 (owner: cut CI minutes after the Actions budget ran out): PRs and pushes to `main` run Linux only (3.9, 3.12); the macOS job (3.12 + `/bin/bash` 3.2) runs only when started by hand (Actions → CI → Run workflow). The owner's local macOS runs before each push cover macOS day to day. A new push cancels the PR's running job. Then a first green run on a pushed branch (needs-owner: yes, the owner pushes).

### T18 README (M, needs-owner: yes for the GIF)
- Goal: README with: an intro; a GIF placeholder `docs/goblin.gif`, which the owner records; install for macOS / 42 Linux (pipx or `python3 -m pip install --user pipx`, `~/.local/bin` on PATH) / WSL (log in the WSL home, never under `/mnt/c`); the rc lines `command -v goblin >/dev/null && eval "$(goblin init zsh)"`, with "put it last"; `GOBLIN_PLACEMENT=none` + recipes for oh-my-zsh, starship (custom module printing the exported `$GOBLIN_SEGMENT_PLAIN`, Q6) and p10k; the config reference; moods table; privacy; known gaps (compound commands, `git -C`, git aliases, IDEs, bash < 5 duration resolution, TMOUT after eval, NFS interleaving, `goblin` commands never snort); event contract v1 copied verbatim from SOW §6.
- Owns: `README.md`, `docs/` (GIF by the owner).
- Depends on: none (content from design and SOW). parallel: yes
- Acceptance: `python3 -c "import re,sys; t=open('README.md').read(); need=['pipx','WSL','starship','p10k','oh-my-zsh','Known gaps','contract v1','GOBLIN_PLACEMENT','GOBLIN_SEGMENT_PLAIN']; m=[n for n in need if n not in t]; sys.exit(str(m) if m else 0)"` exits 0, and the owner adds the GIF.

### T19 CLI: config refresh, `status`, `doctor` (M)
- Carried over from round 7 review: until `record` calls `config.refresh_cache()`, `events = false` and `log_commit_messages = false` in config.toml have no effect. Wire it here and test both switches end to end. Don't release between round 7 and T19.
- Goal: `record` calls `config.refresh_cache()`; `init` calls it too (to bake idle seconds); `status` prints the mood, the last 5 events (`events.read_recent`), the events/config/state paths; `doctor` prints `ok|warn|fail  <check>  <detail>` lines for: `GOBLIN_HOOK` and `GOBLIN_HOOK_SHELL`, folder/file writability and modes (0700/0600), `goblin prompt` p50/p95 over 20 runs in a temp state dir, the Python version, the shell; for bash, the bash-preexec version, TMOUT vs. the baked idle; Both commands exit 0.
- Owns: `src/prompt_goblin/cli.py`, `tests/test_status_doctor.py`.
- Tests: the output contains each check name; loose modes → warn; no hook env → fail line; status works with no files at all; the hot path is still clean.
- Depends on: T15, T16. parallel: yes (with nothing else in cli.py)
- Acceptance: `python3 -m pytest tests/test_status_doctor.py tests/test_hotpath.py tests/test_cli_prompt.py -q`, then `goblin doctor; goblin status`

### T20 Remaining acceptance tests: AC7, AC8 (S)
- Carried over from round 8 review (nits, re-loaded zsh only): a TMOUT the user sets between loads to exactly the goblin's idle value counts as ours (doctor says `on`); a `trap ... ALRM` added between loads is reported as `off:user-tmout` instead of `off:user-alrm-trap`.
- Carried over from round 6 review (nit): `tests/test_acceptance_hooks.py:45` compares `/bin/bash` with PATH bash and ignores `GOBLIN_TEST_BASH`; with that variable set to `/bin/bash`, both bash params run `/bin/bash` (local runs only).
- Carried over from round 7 review (nits, details in 03_review/output/review.md of round 7): a mood event can be logged although saving state failed; a background commit event can name the wrong commit if HEAD moves fast; four test-hygiene points.
- Carried over from round 5 review (nits): zsh.sh probe cleanup uses an `rm` fork per zsh start (use `zf_rm` from zsh/files); a missing `~/.local/state` is created with the user's umask (create it 0700 like the prompt-goblin dir); end-to-end tests find goblin via `sys.executable`, which misses `pip --user` installs (also try the `sysconfig` scripts dir).
- Carried over from round 3 review (low): in `tests/test_r3_zsh_real.py`, the `ps` test can't fail (no goblin process is alive during `sleep 3`): make it catch goblin while it runs (e.g. a slow wrapper) or remove it in favour of the argv-wrapper test; the decay test must check the mood stays non-ok for the full decay count before ok; remove the dead helpers and unused locals.
- Goal: `test_acceptance_misc.py`: AC7: run a few prompts, delete state.json, config.cache.json and events.jsonl, run again → no stderr, all three recreated, log mode 0600; AC8: a pty shell runs `sleep 3 s3cr3t-arg`, and a background thread samples `ps -eo args` every 50 ms during and after it. No line containing `goblin` contains `s3cr3t`.
- Owns: `tests/test_acceptance_misc.py`.
- Depends on: T19. parallel: yes (with T21)
- Acceptance: `python3 -m pytest tests/test_acceptance_misc.py -q`, then the full suite `python3 -m pytest -q`

### T21 Manual shell matrix (M, needs-owner: yes)
- Goal: SOW §11 matrix: zsh macOS; bash 3.2 macOS; zsh + bash on a 42 machine, including two shells committing at once on the NFS home; bash on WSL.
- Per cell: the AC1, AC2, AC4, AC5 (real 10-minute idle in zsh; vim 10 min → no snort) and AC8 (`ps` by eye) checks, plus `pipx install .` and `goblin doctor` output.
- Owns: `04_test/output/manual-matrix.md`.
- Depends on: T19 (T20 recommended). parallel: yes (with T20)
- Acceptance: every cell is marked pass/fail with notes, and any fail becomes a finding for 02.

## Round 10 (v1 bug fix)

### T23 Re-loading the rc file stacks goblin faces in the prompt (S, bug)
- Reported by the owner 2026-12-11 with a screenshot: each `source ~/.zshrc` adds another face to `RPROMPT`, e.g. `[2] (; _ ;) (^ 3 ^)~ (^ 3 ^)~`; the old faces never go away.
- Cause (zsh only): the hook remembers the segment it last put in `RPROMPT` in `__goblin_prev` and strips it before adding the new one (`zsh.sh:55-56` after the fix). On load, the `typeset -g ... __goblin_prev=` line (`zsh.sh:13` after the fix) reset it, so after a re-load the old segment was no longer known and stayed in `RPROMPT` for good. bash is not affected: `bash.sh:8-9` loads the hook only once per shell (`__goblin_loaded`), so a second `source` or `eval` is a no-op.
- Fix: on load, if `__goblin_prev` is already set, first strip it from `RPROMPT` (quoted, so pattern characters match literally), then reset. Do not touch anything else in the user's prompt.
- Tests: pty zsh and bash, source the rc file 3 times, run a failing command → exactly one goblin face in the prompt, the user's own `RPROMPT`/`PS1` text unchanged. Prove red on the current hook first.
- Owns: `src/prompt_goblin/hooks/zsh.sh`, `src/prompt_goblin/hooks/bash.sh`, new `tests/test_r10_reload.py`.
- Depends on: round 9 merged. parallel: yes (with T21).
- Acceptance: `python3 -m pytest tests/test_r10_reload.py -q`, then the full suite.

### T25 Sync the event-log contract text into the commit-garden SOW (S, needs-owner: yes, other repo)
- Found by `_tools/integration_commit_garden.py` check 8 (2026-12-11): commit-garden `00_brief/SOW.md` lines 69-93 say they are identical in all three SOWs but lag prompt-goblin SOW §6 rev. 2.2 (missing: permissions and NFS caveat, flock/trim and `(inode, offset)` + de-duplication rule, `command.name` null incl. exit 127, `branch` "HEAD" when detached, `message` null with `log_commit_messages=false`, `errors` always null in v1; Writing/Reading/Clock/Size wording differs).
- The code on both sides is compatible (checks 1-7 pass); only the commit-garden document is behind. The campfire SOW needs the same copy.
- Owner's task (or the commit-garden session's, on the owner's OK): copy §6 rev. 2.2 word for word into both SOWs. Done when check 8 passes.

## Milestone 5 (v1.1): goblin and commit-garden

Design: `design-v1.1.md` (sections A = T22, B = T24). Owner answers of 2026-12-11 are folded in there.
Open owner decisions: D1 (§6 `garden` row, SOW rev. 2.3), D2 (terminal stays text-only), D3 (demo repo).
Common rule for the demo repo tasks: work only in the demo repo checkout the owner names; never write
to commit-garden.

### T22a Contract text: `garden` row, SOW rev. 2.3 (S, needs-owner: yes, all three SOWs)
- Goal: update the §6 `garden` row in this SOW to design-v1.1 A.1 (`stage`, `health`, `change`, `x`, `y`, `screen`) as rev. 2.3, and copy §6 word for word into the commit-garden and campfire SOWs (do it together with T25).
- Owns: `00_brief/SOW.md` (owner edits); the other two SOWs are the owner's.
- Depends on: owner decision D1. parallel: yes
- Acceptance: `python3 -I _tools/integration_commit_garden.py` check 8 passes; the `garden` row is identical in all three SOWs.

### T22b commit-garden writes `garden` events (M, needs-owner: yes, other repo)
- Goal: the request block in design-v1.1 A.1, pasted by the owner as a task in commit-garden and built there.
- Owns: commit-garden only (not this repo).
- Depends on: T22a. parallel: yes
- Acceptance: that repo's tests from the request item 5; a commit counted by the widget appends one valid `garden` line with `x`/`y` on macOS/X11.

### T22c Glance faces and display rule (S)
- Goal: six `glance_*` entries in `faces.FACES` (design-v1.1 A.5 table); `mood.GLANCE_OVER` and `mood.glance_display(display, change, side)`; `step` unchanged.
- Owns: `src/prompt_goblin/faces.py`, `src/prompt_goblin/mood.py`, new `tests/test_glance_faces.py`.
- Depends on: none. parallel: yes
- Acceptance: `python3 -m pytest tests/test_glance_faces.py tests/test_faces.py tests/test_mood.py -q`

### T22d Garden tail reader, direction rule, config and state keys (M)
- Goal: new `src/prompt_goblin/glance.py` (imports `os`, `json` only): `read_garden(path, cursor)` and `side_for(win, gx, gy, plant_side)` per A.3/A.4; `state.DEFAULT_CONFIG` + `config.py` gain `plant_side` (left|right, default right) and `garden_glance` (default true); `DEFAULT_STATE`/`load_state` gain `garden_cursor`, `glance`, `garden_seen_ts`, validated, with old state files still loading.
- Owns: new `src/prompt_goblin/glance.py`, `src/prompt_goblin/state.py`, `src/prompt_goblin/config.py`, new `tests/test_glance.py`.
- Depends on: none. parallel: yes
- Acceptance: `python3 -m pytest tests/test_glance.py tests/test_state.py tests/test_config.py -q`; the unchanged-file case never calls `open`.

### T22e Window locator (M)
- Goal: new `src/prompt_goblin/winpos.py` per A.2: skip conditions, osascript (Terminal.app, iTerm2; tty only as an argv argument), X11 (`$WINDOWID` or the active window; xdotool, else xprop + xwininfo), pure parsers, 2 s timeout, cache `<state_dir>/win/<ttykey>.json` (0700/0600, atomic) with TTL 60 s / denied 24 h / consent flag; `refresh_if_due(tty, cfg, st)` for `record`, `locate(tty, foreground=True)` for `doctor`.
- Owns: new `src/prompt_goblin/winpos.py`, new `tests/test_winpos.py`.
- Depends on: none. parallel: yes
- Acceptance: `python3 -m pytest tests/test_winpos.py -q` with stub binaries only (no real osascript/X in tests); background mode never runs osascript without the consent flag.

### T22f Wire the glance: prompt, record, doctor, hooks, README (M)
- Goal: `--tty` flag for `prompt` and `record` (hand parser); `cmd_prompt` reads garden events (only when `garden_glance`, real commands only), applies `glance_display` + `side_for` with the cached window, saves cursor/pending/`garden_seen_ts`; `record` calls `winpos.refresh_if_due`; `doctor` prints the `garden`, `window`, `direction` lines (A.6); zsh passes `--tty "$TTY"`, bash computes `__goblin_tty` once at load; README section "Garden glance" (privacy line, `plant_side`, Wayland/WSL/ssh/tmux fall back, run `goblin doctor` once on macOS).
- Owns: `src/prompt_goblin/cli.py`, `src/prompt_goblin/hooks/zsh.sh`, `src/prompt_goblin/hooks/bash.sh`, `tests/test_hotpath.py`, `README.md`, new `tests/test_r11_glance_e2e.py`.
- Depends on: T22c, T22d, T22e (T23 merged).
- Acceptance: `python3 -m pytest tests/test_r11_glance_e2e.py tests/test_hotpath.py tests/test_status_doctor.py -q`, then the full suite; the A.8 e2e cases pass in zsh and bash; `ps` still shows no command arguments.

### T22g Manual glance check (S, needs-owner: yes)
- Goal: with the real commit-garden (T22b): macOS Terminal.app and iTerm2 (widget left, then right of the window; first `goblin doctor` and any consent dialog noted), 42 X11 (zsh, bash), one Wayland or WSL fallback cell.
- Owns: `04_test/output/manual-glance.md`.
- Depends on: T22b, T22f.
- Acceptance: each cell has pass/fail and the `goblin doctor` lines; any fail becomes a finding for 02.

### T24a Mood export and agreement test (S)
- Goal: `_tools/export_moods.py` per design-v1.1 B.2, writing the committed `02_build/output/goblin-moods.js`; `tests/test_export_moods.py` (fresh export == committed file; every classify branch and display value covered; deterministic). Re-run the export when T22c lands (the test enforces it).
- Owns: new `_tools/export_moods.py`, `02_build/output/goblin-moods.js`, new `tests/test_export_moods.py`.
- Depends on: none. parallel: yes
- Acceptance: `python3 -I _tools/export_moods.py && python3 -m pytest tests/test_export_moods.py -q`; `python3 -I _tools/links.py` passes.

### T24b Create the demo repo (S, needs-owner: yes)
- Goal: empty repo (name per D3) with `README.md` stub and MIT `LICENSE`; the owner gives the local path.
- Depends on: owner decision D3. parallel: yes
- Acceptance: the path exists and is a git repo on its own default branch.

### T24c Sprites and renderer (S, demo repo)
- Goal: `sprites.js` (design-goblin.md rects for six moods + the snort sprite of B.3), `goblin.js` (inline SVG, `crispEdges`, `role="img"` + label, `ok` fallback for unknown keys, panic shake class).
- Owns: `sprites.js`, `goblin.js`, `tests/sprites.test.mjs`.
- Depends on: T24b. parallel: yes (with T24d)
- Acceptance: `node --test tests/` passes; each sprite stays in 0..15 and every mood in `goblin-moods.js` has a sprite or uses the fallback.

### T24d Engine port (S, demo repo)
- Goal: copy `goblin-moods.js` from T24a; `engine.js` ports `classify`, `badge_for`, `step`, `force` and the rm flag scan (§6.3 forms) without hard-coded faces or defaults.
- Owns: `goblin-moods.js` (copied), `engine.js`, `tests/engine.test.mjs`.
- Depends on: T24a, T24b. parallel: yes (with T24c)
- Acceptance: `node --test tests/` passes every exported case and the rm-form table.

### T24e Page, shell and styles (M, demo repo)
- Goal: `index.html` (CSP, no inline script), `style.css` (palette, layout, ≤480 px stack, reduced motion), `shell.js` (commands table B.4, history, Ctrl-C, 20 s idle with live sleepy and snort, quick buttons), `fonts/` (OFL woff2 + OFL.txt).
- Owns: `index.html`, `style.css`, `shell.js`, `fonts/`, `tests/shell.test.mjs`.
- Depends on: T24c, T24d.
- Acceptance: `node --test tests/` (command table, idle → snort, empty Enter no change); in a browser opened from `file://` with the network off: the AC1/AC2 sequence (`false` → sad [1], `true` ×3 → ok) and keyboard-only use work, no console errors, no horizontal scroll at 320 px.

### T24f GIF mode, README, itch zip (S, demo repo)
- Goal: `#gif` script from B.6; README (run locally, the copy-in step from T24a, the zip command, recording + ffmpeg line, font licences).
- Owns: `shell.js` (GIF mode block only), `README.md`.
- Depends on: T24e.
- Acceptance: `index.html#gif` plays the B.6 sequence in about 20 s, and instantly with reduced motion; the README zip command produces a zip with `index.html` at its root.

### T24g Visual check, publish, record the GIF (S, needs-owner: yes)
- Goal: side-by-side with `00_brief/design-reference.png`; upload to itch.io; record `docs/goblin.gif` here (fixes the known broken link).
- Owns: `docs/goblin.gif`, `04_test/output/demo-check.md`.
- Depends on: T24f.
- Acceptance: `python3 -I _tools/links.py` passes with no broken links; demo-check.md records pass/fail for look, keyboard, mobile and reduced motion.

### T26 Pixel goblin in the real terminal: `goblin status` (design approved 2026-12-20)
Design: `design-t26.md`. Owner decision D2 (2026-12-11): the real terminal also gets a small pixel goblin, from the T24 sprites. Never in the prompt segment or on the `goblin prompt` hot path. Owner decisions 2026-12-20: Q1 goblin beside the text; Q2 no animation for now, decide again after T26b.

### T26a Sprite in `goblin status` (M)
- Goal: new `src/prompt_goblin/sprites.py` (rects, 256-colour table, `color_level`, `rows`, `beside`; design-t26 §2-§4); `cmd_status` shows sprite, text face or plain text (§1, §3, §5), and no longer prints nothing when an event does not fit the locale (§5); README (§6). `sprites` is imported only inside `cmd_status`, on a terminal.
- Owns: new `src/prompt_goblin/sprites.py`, `src/prompt_goblin/cli.py` (status only), new `tests/data/sprites.js` (unchanged copy from the demo repo), new `tests/test_sprites.py`, new `tests/test_status_pixels.py`, `tests/test_hotpath.py` (one `FORBIDDEN` entry), `README.md`.
- Depends on: owner approval of design-t26; T22f, T24c (both merged). parallel: yes (only task in its round)
- Acceptance: `python3 -m pytest tests/test_sprites.py tests/test_status_pixels.py tests/test_status_doctor.py tests/test_r8_e2e.py tests/test_hotpath.py -q`, then the full suite, on Python 3.9 too (CI); `cmp tests/data/sprites.js ../prompt-goblin-demo/sprites.js` is silent; `goblin status | cat` is byte for byte the same as before the change; the existing status tests are not edited.

### T26b Look at it in real terminals (S, needs-owner: yes)
- Goal: `goblin status` by eye in Terminal.app and iTerm2, each with a light and a dark theme; once in tmux or over ssh; once on a 42 machine if one is at hand. Moods: `goblin pet`, `goblin sleep`, `false` (sad), `rm -rf ./no-such-folder` (panic). Look for gaps between rows, odd colours, and the right mood. Then answer Q2 (animation).
- Owns: `04_test/output/manual-pixels.md`.
- Depends on: T26a.
- Acceptance: each terminal has pass/fail and its `TERM`/`COLORTERM`; a fail becomes a finding for 02.

### T27 Moving goblin: `goblin status --animate` (design approved 2026-12-20; look approved by the owner the same day)
Design: `design-t27.md`. Owner choice 2026-12-20: a new option, blinking and small moves until Ctrl-C. Plain and piped `goblin status` stay unchanged. Owner decisions 1-6: all as recommended, with the mood followed live.

### T27a Build `--animate` (M)
- Goal: new `src/prompt_goblin/animate.py` (`MOVES`, `frame`, `play`; design-t27 §1-§4); `sprites.rows` takes an optional face and `beside` is split for reuse (§2); `goblin status --animate` plays, then prints the normal status (§3, §5); README row and two sentences (§5). `animate` is imported only for `--animate`.
- Owns: new `src/prompt_goblin/animate.py`, `src/prompt_goblin/sprites.py`, `src/prompt_goblin/cli.py` (status and its arguments only), new `tests/test_animate.py`, new `tests/test_status_animate.py`, `tests/test_hotpath.py` (one `FORBIDDEN` entry), `README.md`.
- Depends on: owner approval of design-t27; T26a. parallel: yes (only task in its round)
- Acceptance: `python3 -m pytest tests/test_animate.py tests/test_status_animate.py tests/test_sprites.py tests/test_status_pixels.py tests/test_t26_acceptance.py tests/test_hotpath.py -q`, then the full suite, on Python 3.9 too (CI); existing status and sprite tests are not edited; with the same state, `goblin status` in a terminal and in a pipe is byte for byte the same as before the change, and `goblin status --animate | cat` equals `goblin status | cat`; after Ctrl-C the screen equals plain `goblin status` for all six moods and the exit code is 0; a mood change in the state file shows while playing; after SIGTERM, SIGHUP, SIGKILL (between frames) and Ctrl-Z the cursor is visible; `fg` draws a new block, `bg` and `&` end by themselves; too narrow or under 9 rows never plays; the command creates nothing on disk; no half blocks outside the face that the still goblin does not have; the new tests take under 15 s and leave no process running.

### T27b Look at it in a real terminal (S, needs-owner: yes)
- Goal: `goblin status --animate` by eye in the owner's terminal, before the merge: ok, happy (a successful `make`), sad, panic, sleepy and love. Look for thin lines during the blink and the hop, flicker, speed, and the cursor; change the mood from a second window; Ctrl-Z and `fg`; make the window narrow; Ctrl-C.
- Owns: `04_test/output/manual-pixels.md` (new section).
- Depends on: T27a.
- Acceptance: each mood has pass/fail; a fail becomes a finding for 02.

### T28 Goblin greets a new terminal (design: `design-t28.md`, approved 2026-12-20)
Owner wish 2026-12-20: the still pixel goblin with the `mood` and `counters` lines once above the first prompt of a new terminal; not above later prompts, no animation. Built on round 17 (branch `build/round-18`).

### T28a Build `--brief`, `greet` and the init-time greeting (S)
- Goal: `goblin status --brief` (design-t28 §1.1); config key `greet`, default false (§1.2); `goblin init` adds the header line `__GOBLIN_GREET=` / `__GOBLIN_GREET=1` after the two existing lines (§1.3); both hooks print the greeting once, last inside their `if` body, guarded by `GOBLIN_GREETED_TTY` (§1.4, §2); README changes exactly as §5.
- Owns: `src/prompt_goblin/cli.py` (status arguments, `cmd_status`, `cmd_init` only), `src/prompt_goblin/state.py` (`DEFAULT_CONFIG` only), `src/prompt_goblin/hooks/zsh.sh` and `bash.sh` (the one greeting statement each), new `tests/test_greet.py`, `README.md`.
- Depends on: owner approval of design-t28; T27a. parallel: yes (only task in its round)
- Acceptance: the full suite passes unchanged, on Python 3.9 too (CI); `goblin prompt`, `goblin record`, `precmd` and `preexec` are byte for byte unchanged and `tests/test_hotpath.py` passes; with `greet` false the init output differs only by the `__GOBLIN_GREET=` line and no extra process starts; `goblin status --brief` equals the first two lines of `goblin status` (terminal and pipe) and creates or changes nothing on disk; in a pty with `greet = true`, zsh and bash each: an interactive shell greets once; `source ~/.zshrc` (or `~/.bashrc`), `exec zsh` / `exec bash` and a nested shell do not greet again; a shell with a different `$TTY` in the inherited `GOBLIN_GREETED_TTY` greets; `zsh -c`, `bash -c` and output to a pipe never greet; a narrow window or `NO_COLOR` shows the text-face lines; the new tests take under 15 s and leave no process running.

### T28b Look at it in a real terminal (S, needs-owner: yes)
- Goal: with `greet = true` in the config: a new Terminal window and tab, a tmux pane, a VS Code terminal, an ssh login (if the other host has goblin); then `source ~/.zshrc`, `exec zsh` and `zsh` in the same tab (no second goblin); a narrow window; check that start-up does not feel slower.
- Owns: `04_test/output/manual-pixels.md` (new section).
- Depends on: T28a.
- Acceptance: each case has pass/fail; a fail becomes a finding for 02.

### T29 Redraw on mood change, fresh mood on start (design: `design-t29.md`, approved 2026-12-20)
Owner wishes 2026-12-20: the still goblin redraws above the next prompt when the mood changes (not above every prompt); a new terminal wakes it with a fresh mood, counters kept; the sleepy "z" without thin lines if cheap. Branch `build/round-19`.

### T29a Build `--mood-line`, `redraw`, `--wake` and the whole-cell "z" (S)
- Goal: `goblin prompt --mood-line` (design-t29 §1.1); config key `redraw`, default false, baked as `__GOBLIN_REDRAW=` after `__GOBLIN_GREET=` (§1.2); both hooks seed `__goblin_shown` on the first prompt and draw `goblin status --brief` once when the mood line differs (§1.3); `goblin status --brief --wake` and the greeting passes `--wake` (§1.4, §2); `sprites.TERMINAL_FACES` for sleepy (§1.5); README: config line `redraw = false` with a one-line comment, one paragraph under "Turn it on" (redraw, wake with `greet`, ~35 ms on prompts where the mood changed).
- Owns: `src/prompt_goblin/cli.py` (`parse_prompt_args` flags, `cmd_prompt` output, `cmd_init` header, status arguments and `cmd_status`), `src/prompt_goblin/state.py` (`DEFAULT_CONFIG` only), `src/prompt_goblin/sprites.py`, `src/prompt_goblin/hooks/zsh.sh` and `bash.sh` (`__goblin_set`, `__goblin_precmd`, the greeting statement), `tests/stub_goblin.sh`, new `tests/test_t29_redraw.py`, `README.md`.
- Depends on: owner approval of design-t29; T28a (merged). parallel: yes (only task in its round)
- Acceptance: the full suite passes with existing tests unedited (only the stub gains `--mood-line`), on Python 3.9 too (CI); `tests/test_hotpath.py` passes; without `--mood-line` `goblin prompt` output is byte for byte unchanged; with `redraw` false the init output differs only by the `__GOBLIN_REDRAW=` line, no `--mood-line` and no extra process per prompt; all tests in design-t29 §5 pass in zsh and bash (bash 3.2 syntax), with `set -u` and `set -e` in the rc file; never more than one picture per prompt; `TRAPALRM` never draws; `--wake` leaves `state.json` untouched when the mood is already `ok`/0 and keeps counters otherwise; the sleepy terminal sprite has no half block in rows 0-3, x13-15, and `sprites.FACES` still equals `tests/data/sprites.js`; the new tests take under 20 s and leave no process running.

### T29b Look at it in a real terminal (S, needs-owner: yes)
- Goal: with `greet = true` and `redraw = true`: `false` (sad picture once), `false` again (none), three `true` (ok picture once), `goblin pet` (love), empty Enter (none); a second window sees the change on its next command; store a sad mood, open a new tab (greets `ok`); `source ~/.zshrc`, `exec zsh` (no picture); a narrow window; `goblin sleep` then `ls` (sleepy picture: does the new "z" read as a "z", no thin lines); does a prompt with a redraw feel slow.
- Owns: `04_test/output/manual-pixels.md` (new section).
- Depends on: T29a.
- Acceptance: each case has pass/fail; a fail becomes a finding for 02; the owner says yes or no to the new "z".

**T30 dropped 2026-12-21** after the owner's checks in macOS Terminal (scrollback lost, `less` scrambled); see `design-t30.md`. T30a and T30b will not be built.

### T30a Build the pinned goblin area, `redraw = "pinned"` (M)
- Goal: `redraw` accepts `"pinned"` (design-t30 §2), baked as `__GOBLIN_REDRAW=pinned`; `goblin status --pinned [--wake] --cols=N` prints `H` and the area escapes (§2); the zsh hook renders at init (replacing the greeting picture, `--wake` under the T28 guard), makes room on the first prompt in a terminal without an area, paints from the cached picture on every prompt after a real command, re-renders only on a mood or size change, moves the cursor below the area after `clear`/`reset`, replaces the built-in `clear-screen` widget, suspends the area under `H + 6` rows and resets the region on exit (§3); new `tests/vtscreen.py`; README: `redraw = "pinned"` marked experimental, zsh only, with the §4 gaps in one short list.
- Owns: `src/prompt_goblin/cli.py` (`cmd_init` header value, status arguments, `cmd_status`), `src/prompt_goblin/config.py` (`_valid` for `redraw`), `src/prompt_goblin/sprites.py` (only if a width-taking helper is needed), `src/prompt_goblin/hooks/zsh.sh`, `tests/stub_goblin.sh`, new `tests/vtscreen.py` and `tests/test_t30_pinned.py`, `README.md`.
- Depends on: owner approval of design-t30; T29a (PR #19, branch `build/round-19`; this branch stacks on it). parallel: yes (only task in its round)
- Acceptance: the full suite passes with existing tests unedited (only the stub gains `status --pinned`), on Python 3.9 too (CI); `tests/test_hotpath.py` passes; with `redraw` false or true the init output and the hook behaviour are byte for byte as in T29, and `bash.sh` is unchanged; all tests in design-t30 §5 pass with `set -u` and `set -e` in the rc file; no extra process on a prompt where mood and size are unchanged; `TRAPALRM` and empty Enter never paint; every `DECSTBM` the hook sends is inside `ESC7`/`ESC8`; the new tests take under 30 s and leave no process running.

### T30b Look at it in macOS Terminal and iTerm2 (S, needs-owner: yes)
- Goal: with `redraw = "pinned"`, in Terminal first, then iTerm2: (1) `seq 300`, then scroll up: are lines 1-280 in the scrollback? (2) `man ls`, page down: does the whole page scroll, top rows too? (3) `false`, `true` x3, `goblin pet`: the goblin changes in place, no new picture; (4) empty Enter, idle sleep: nothing moves; (5) `clear`, Ctrl-L, `reset`, `vim` then `:q`, `top` then `q`; (6) resize taller, shorter, very short, narrow; (7) new tab with text on screen, `source ~/.zshrc`, `exec zsh`, `zsh` then `exit`; (8) tmux if used; (9) does a prompt feel slower.
- Owns: `04_test/output/manual-pixels.md` (new section).
- Depends on: T30a.
- Acceptance: each case has pass/fail; (1) and (2) decide design-t30 decision 2 (keep top, try bottom, or drop); the owner says keep the experiment, make it recommended, or drop it.

### T31 The greeting goblin moves until the first command (design: `design-t31.md`)
Owner wish 2026-12-21 ("Do it"): every time a terminal opens, the goblin moves, not a still picture; typing works meanwhile. zsh only; bash keeps the still greeting. Branch `build/round-20`, stacked on `build/round-19`.

### T31a Build `--live` and the moving first prompt (M)
- Goal: `goblin status --brief --wake --live --cols=N --lines=N` and `animate.steps` (design-t31 §2.1); the zsh greeting statement asks for `--live` and falls back to the still greeting (§2.2); the first prompt carries the frames, a `zselect` ticker in a process substitution wakes zle through `zle -F`, the handler swaps frames with `zle reset-prompt` and skips frames after completion widgets (§2.3, §2.4); every stop in §2.5 and §3; new `tests/vtscreen.py` and `tests/test_t31_live.py`; the stub learns `--live`; README: one paragraph under "Turn it on" (zsh moves until the first command, bash stays still, `NO_COLOR` stays still).
- Owns: `src/prompt_goblin/cli.py` (status arguments and `cmd_status` only), `src/prompt_goblin/animate.py`, `src/prompt_goblin/hooks/zsh.sh`, `tests/stub_goblin.sh`, new `tests/vtscreen.py` and `tests/test_t31_live.py`, `README.md`.
- Depends on: owner approval of design-t31; T29a (PR #19). parallel: yes (only task in its round)
- Acceptance: the full suite passes with existing tests unedited (only the stub gains `--live`; T28/T29 greeting tests may change only where the greeting now sits in the first prompt), on Python 3.9 too (CI); `tests/test_hotpath.py` passes and `goblin prompt`/`record` are byte for byte unchanged; `bash.sh` is unchanged; with `greet` false the zsh hook starts no ticker and no extra process; all tests in design-t31 §4 pass with `set -u` and `set -e` in the rc file; no test sees a hidden cursor at the end, a line on screen that differs from the typed command, or a ticker pid alive 1 s after a stop; nothing writes to the terminal except zle and the greeting fallback; the new tests take under 30 s and leave no process running.

### T31b Look at it in macOS Terminal (S, needs-owner: yes)
- Goal: with `greet = true` and `redraw = true`: (1) a new window and a new tab: the goblin blinks above the first prompt; (2) type a command while it blinks, use Tab, Ctrl-R, Ctrl-L, then Enter: the command runs, the still goblin stays above it, no second picture; (3) empty Enter and Ctrl-C at the first prompt; (4) resize narrower and wider while it blinks; (5) quit Terminal with windows open and start it again (restored windows); (6) leave a new tab alone for the sleepy time: it stops with eyes open; (7) `source ~/.zshrc`, `exec zsh` (no new goblin); (8) Activity Monitor shows no lasting `zsh` child after the first command or after closing the tab; (9) does opening a terminal or typing feel slower.
- Owns: `04_test/output/manual-pixels.md` (new section).
- Depends on: T31a.
- Acceptance: each case has pass/fail; a fail becomes a finding for 02; the owner says keep it, or change decision 1 or 2 of design-t31.

### T32 The goblin always sits above the current prompt and vanishes on Enter (design: `design-t32.md`)
Owner's decision 2026-12-21 (firm): in zsh the pixel goblin moves above the current prompt, the prompt is redrawn without it on Enter (transient), the small face is hidden while it shows. Replaces T29's printed redraw and T31's first-prompt greeting in zsh; bash unchanged. Branch `build/round-21`.

### T32a Build the transient moving goblin (M)
- Goal: `goblin status --frames [--wake]` (design-t32 §3.1, replaces `--live`); `goblin prompt --head` (§3.2); the zsh hook composes frames per prompt, shows them in PROMPT, runs the T31 ticker, does the transient on line-finish and `TRAPINT`, re-installs in `line-init`, handles resize, tall buffer, sleepy time, themes and the start of a terminal (§3.3-§3.8, §4); remove the zsh parts listed in §5; stub learns `--frames` and `--head`; `tests/vtscreen.py` gains a scrollback list; `tests/test_t31_live.py` is replaced by `tests/test_t32_transient.py`; README: the `redraw` and `greet` paragraphs for zsh.
- Owns: `src/prompt_goblin/cli.py` (prompt flag, status arguments, `cmd_status`, `cmd_init` only), `src/prompt_goblin/animate.py`, `src/prompt_goblin/hooks/zsh.sh`, `tests/stub_goblin.sh`, `tests/vtscreen.py`, `tests/test_t31_live.py` (removed or cut down), new `tests/test_t32_transient.py`, T28/T29/T31 acceptance tests only where the zsh behaviour changed by design, `README.md`.
- Depends on: owner approval of design-t32 (decisions 1-3); T31a (#20). parallel: yes (only task in its round)
- Acceptance: full suite green, on Python 3.9 too (CI); `goblin prompt` without `--head` and `goblin record` byte for byte unchanged and `tests/test_hotpath.py` green; `bash.sh` unchanged and the bash tests unedited; with the key off the zsh hook calls no `--frames`, starts no ticker and prints as today; every case in design-t32 §6 passes with `set -u` and `set -e` in the rc file; after several commands, Ctrl-C, empty Enter and a multi-line command exactly one goblin (8 rows) is on screen and the recorded scrollback holds none; typed lines, Up and yank-pop are intact; no ticker pid alive 1 s after a stop or exit; the new tests take under 40 s and leave no process running.

### T32b Look at it in macOS Terminal (S, needs-owner: yes)
- Goal: with `greet = true` and `redraw = true`: (1) new window and tab: the goblin moves above the prompt; (2) run five commands (one failing, one `goblin pet`): one goblin only, on the newest prompt, mood follows; no small face beside it; finished lines show no goblin and no face; (3) scroll back: no goblin pictures; (4) Ctrl-C, empty Enter, a multi-line `for` loop, Ctrl-L, `clear`, `less`/`vim`; (5) resize narrower and wider; a window under 14 lines; (6) the `[n]` badge after a failure; (7) leave it for the sleepy time: "z" face, still; (8) `source ~/.zshrc`, `exec zsh`; (9) Activity Monitor: one `zsh` child at most, none after closing the tab; (10) does typing or opening a terminal feel slower.
- Owns: `04_test/output/manual-pixels.md` (new section).
- Depends on: T32a.
- Acceptance: each case has pass/fail; a fail becomes a finding for 02; the owner keeps it or changes decision 1, 2 or 3 of design-t32.

---

## Parallel groups (rounds)

| Round | Tasks (run together) | Gate after round |
|---|---|---|
| 1 | T01, T02 (owner), T18 (README draft) | T01 installs |
| 2 | T03, T04, T05, T07, T13, T14, T17 | each task's tests green |
| 3 | T06 | — |
| 4 | T08 (owner on 42) | **GO / NO-GO**; NO-GO → T08b, then re-run T08 |
| 5 | T09, T10, T11, T16 | — |
| 6 | T12 | M2 accepted |
| 7 | T15 | M3 accepted |
| 8 | T19 | — |
| 9 | T20, T21 (owner) | M4 accepted → 03 review + 04 test |
| 11 | T22c, T22d, T22e, T24a; owner: T22a, T24b | each task's tests green |
| 12 | T22f; T24c, T24d (demo repo); commit-garden: T22b | v1.1 hooks green |
| 13 | T24e; owner: T22g | 03 review + 04 test of rounds 11-13 |
| 14 | T24f; owner: T24g | v1.1 accepted |
| 15 | T26a (after the owner approves `design-t26.md`) | 03 review + 04 test |
| 16 | owner: T26b | T26 accepted |
| 17 | T27a (after the owner approves `design-t27.md`) | 03 review + 04 test |
| 18 | owner: T27b, before the merge | T27 accepted |
| 19 | T28a (after the owner approves `design-t28.md`; branch `build/round-18`) | 03 review + 04 test |
| 20 | owner: T28b, before the merge | T28 accepted |
| 21 | T29a (after the owner approves `design-t29.md`; branch `build/round-19`) | 03 review + 04 test |
| 22 | owner: T29b, before the merge | T29 accepted |
| 23 | T30a (after the owner approves `design-t30.md`; branch `build/round-20`, stacked on `build/round-19`) | 03 review + 04 test |
| 24 | owner: T30b, before the merge | T30 kept, changed or dropped |
| 25 | T31a (after the owner approves `design-t31.md`; branch `build/round-20`, stacked on `build/round-19`) | 03 review + 04 test |
| 26 | owner: T31b, before the merge | T31 accepted |
| 27 | T32a (after the owner approves `design-t32.md`; branch `build/round-21`) | 03 review + 04 test |
| 28 | owner: T32b, before the merge | T32 accepted |

File ownership check: `cli.py` is owned by T01 → T06 → T11 → T15 → T19, which are in different rounds. `zsh.sh` is owned by T07 → T10. `LICENSE` is owned by T01 → T09. No two tasks in the same round own the same file. T13, T14, T16 and T17 only depend on T01/T05, so they are pulled forward where they are free. Their milestone *acceptance* still happens in its milestone round.

v1.1 ownership: `faces.py`/`mood.py` T22c; `state.py`/`config.py`/`glance.py` T22d; `winpos.py` T22e; `cli.py`, both hooks, `test_hotpath.py` and `README.md` T22f (round 12, alone in those files). T24a only reads `faces.py`/`mood.py`; its committed export is regenerated after T22c (the test fails until then). Demo-repo files never overlap: T24c/T24d own disjoint files; T24f touches only the GIF block of `shell.js`, after T24e.
