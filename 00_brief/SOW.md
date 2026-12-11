# Statement of Work: prompt-goblin (rev. 2.3)

A tiny goblin that lives in your shell prompt. It reacts to what you do in the terminal: it's happy when commands succeed, sulks on non-zero exit codes, panics at norminette errors, and falls asleep when you leave it alone. It is almost useless, and that is the point.

Part of the "useless friends" set (prompt-goblin, commit-garden, campfire). Each is a separate repo and works on its own. prompt-goblin **writes** command and mood events, which commit-garden can **read**; from v1.1 commit-garden also writes `garden` events (`stage`, `health`, `change`, `x`, `y`, `screen`), which prompt-goblin reads for the glance (§6, rev. 2.3).

> **Rev. 2.3 (2026-12-11)** owner decision D1 on design v1.1: the `garden` row in §6 gets `change`, `x`, `y` and `screen` so the goblin can glance toward the plant widget (T22). Still `v:1`: readers skip unknown fields. **§6 changed: copy it into the commit-garden and campfire SOWs (T25).**
>
> **Rev. 2.2 (2026-12-09)** owner decision after round 2 review: the hook sends `w1`/`w2` only when the shell recognises `w1` as a command, alias, function, builtin or keyword; otherwise they are empty and `name` is `null`, whatever the exit code (a mistyped password with `*?[` exits 1, not 127). **§6 changed again: copy it into the commit-garden and campfire SOWs.**
>
> **Rev. 2.1 (2026-12-09)** owner decisions on the design: exit 127 sends no words and logs `name: null`, panic/sad beat snort, signal exits skip decay, `GOBLIN_SEGMENT_PLAIN` for starship, plus approved design deviations D1–D7. **Section 6 changed again (`command.name`): copy it into the commit-garden and campfire SOWs too.**
>
> **Rev. 2 (2026-12-09)** fixes from the review: a single `$?` capture, mood computed in the prompt call (no one-prompt lag), no full command line in argv, a workable idle model, `errors` always null in v1, hash format fixed, lock-protected log trim, rotation detection for readers, file permissions, segment placement, empty-Enter handling, mood precedence, compiled config cache, bash-preexec, pty-based hook tests, early timing check. **Section 6 changed: copy it into the commit-garden and campfire SOWs too.**

---

## 1. Goals

- A Python CLI that adds a small, expressive goblin face to the user's existing prompt.
- Mood changes from real terminal activity: exit codes, specific commands, idle time.
- Writes a shared event log (section 6) so other tools, mainly commit-garden, can react to commits.
- Installs in under a minute and never breaks or noticeably slows the shell.

## 2. Non-goals (v1)

- Replacing the user's prompt or theme (oh-my-zsh, starship, powerlevel10k stay in charge).
- fish, PowerShell, or native Windows cmd.
- Any network access, telemetry or AI.
- Logging full command lines (privacy, see section 8).
- Reading command output (so no norminette error counts in v1, see 5.5).
- Catching commits made in compound commands (`cd x && git commit`) or from IDEs (v1.1 git hook covers IDEs).

## 3. Platforms

| Platform | Shell | Notes |
| --- | --- | --- |
| macOS (own laptop) | zsh (default), bash 3.2 | bash on macOS is old: avoid bash 4+ features in the hook. |
| Linux (42 school machines) | zsh, bash | No root: install with `pipx` (if missing: `python3 -m pip install --user pipx`) or `pip --user`. `~/.local/bin` must be on `PATH`. Home may be on NFS (see 6 and 7). Machines are shared between users. |
| Windows via WSL | bash, zsh | Runs inside Linux. Event file lives in the WSL home, never under `/mnt/c`. |

Python 3.9+ (check what the 42 machines have in milestone 1 and lower the minimum if needed; avoid 3.10+ syntax such as `match` and `X | Y` types). Standard library only at runtime. Dev dependencies (pytest, pexpect) are fine.

## 4. User experience

```
artem@mac ~/libft $                                  (^ v ^)   # last command ok (RPROMPT, zsh default)
artem@mac ~/libft $                              [2] (; _ ;)   # last command failed with exit 2
artem@mac ~/libft $                              [1] (O _ O)!  # norminette found errors
artem@mac ~/libft $                                (- . -) z   # idle, redrawn live (zsh)
```

- The goblin is a **prompt segment** (a short string), not a whole prompt.
- **Placement.** The hook always sets the variable `GOBLIN_SEGMENT`. By default it is shown:
  - zsh: in `RPROMPT` (prepended to any existing `RPROMPT`, re-applied each `precmd`).
  - bash: as a prefix of `PS1` (re-applied each prompt, never duplicated).
  - `GOBLIN_PLACEMENT=none` before the `eval` turns default placement off, for users who put `$GOBLIN_SEGMENT` into their own theme. The README documents oh-my-zsh, starship (`custom` module reading `$GOBLIN_SEGMENT_PLAIN`, which the hook also exports: same text, no colour, no `%{ %}`/`\[ \]` wrappers) and p10k (custom segment).
  - The hook never turns on `prompt_subst` or changes other user shell options.
- An exit code badge `[n]` appears only when non-zero (`show_exit_badge = false` hides it, for themes that already show it).
- Colours via ANSI, wrapped correctly for zsh (`%{ %}`) and bash (`\[ \]`) so line editing doesn't break. Any literal `%` in zsh output is escaped as `%%`. Respect `NO_COLOR` and `color = false`.

### Moods

| Mood | Face | Trigger |
| --- | --- | --- |
| ok | `(o . o)` | Default |
| happy | `(^ v ^)` | Exit 0 and the first word is in `happy_commands`, or the command is `git push` |
| love | `(^ 3 ^)~` | `goblin pet`, `goblin feed`, or a successful commit (see 5.4) |
| sad | `(; _ ;)` | Exit non-zero (except signal exits below), including 127 (command not found) |
| panic | `(O _ O)!` | `norminette` exit non-zero, segfault (exit 139), or `rm` with both `-r` and `-f` flags (in any form: `-rf`, `-fr`, `-r -f`, `--recursive --force`) |
| sleepy | `(- . -) z` | Idle (see "Idle" below) |
| snort | `(o . O)*snort*` | One prompt only, right after waking from sleepy, and only if that command's mood is ok, happy or love |

**Precedence** when several triggers fire for one command: panic > sad > love > happy > ok.

**Own commands:** commands whose first word is `goblin` (`goblin pet`, `goblin sleep`, …) neither trigger, decay nor wake the mood; the prompt after them shows the current state.

**Signal exits:** 130 (Ctrl-C), 146 and 148 (Ctrl-Z / SIGTSTP) do not change the mood, do not count as a decay step and do not show the `[n]` badge (a `command` event is still written). Other exits above 128 count as sad, except 139 (panic).

**Decay:** a mood returns to `ok` after `mood_decay_prompts` prompts (default 3) unless re-triggered. Only prompts that follow a real command count (empty Enter does not decay or re-trigger anything, see 5.1).

**Idle:**
- Idle time = time from the last prompt being drawn to the next command starting (`preexec`). Time spent *inside* a command (vim, a long build) never counts.
- zsh: the hook sets `TMOUT = idle_minutes * 60` and a `TRAPALRM` that switches the segment to sleepy and redraws with `zle reset-prompt`, so the goblin falls asleep **while you watch**. The user's own `TMOUT`/`TRAPALRM` are preserved; if either is already set, live sleep is off and only the snort below applies.
- bash: no live redraw. When the next command starts after an idle gap ≥ `idle_minutes`, the following prompt shows snort.
- In both shells, the first prompt after an idle gap shows snort (one prompt), then the normal mood for that command applies. If that command's mood is panic or sad, it is shown at once instead and there is no snort; the wake is used up either way.

**One goblin.** Mood state is global (one `state.json` shared by all open shells): petting it in one terminal shows love in the others on their next prompt. The `[n]` badge is per shell (it comes from that shell's own `$?`).

Faces, colours and thresholds are data (a table in `faces.py` plus config), not code, so they're easy to extend.

### CLI

| Command | What it does |
| --- | --- |
| `goblin init zsh` / `goblin init bash` | Prints the hook script. The user adds `eval "$(goblin init zsh)"` to `.zshrc`. |
| `goblin prompt --shell zsh\|bash --exit N --w1 WORD --w2 WORD [--rmrf] [--idle-s S] [--no-cmd]` | Computes the mood (pure engine), updates `state.json`, prints two lines: the shell-escaped segment and the plain segment. Called by the hook. Must be fast (section 7). |
| `goblin record --exit N --w1 WORD --w2 WORD --duration MS` | Appends events (section 6) and runs commit detection. Called by the hook in the background. Never touches `state.json` except the config cache. |
| `goblin pet`, `goblin feed` | Sets mood to love and prints a cute line. |
| `goblin status` | Mood, last events, event file path, config path. |
| `goblin sleep` | Forces sleepy. |
| `goblin doctor` | Checks the hook is active in this shell (`GOBLIN_HOOK=1` and `GOBLIN_HOOK_SHELL` are exported by init), paths are writable and have the right permissions, `goblin prompt` timing (p50/p95 over 20 runs), Python version and the shell type. |

## 5. How it works

### 5.1 Hook script

zsh uses `preexec` + `precmd` via `add-zsh-hook` (so existing hooks keep running). bash uses a **vendored copy of bash-preexec** (MIT, attributed in LICENSE), or the user's own copy if it is already loaded. We do not write our own `DEBUG` trap. Existing `PROMPT_COMMAND` is preserved, including the array form (bash 5.1+).

`preexec`:
- Stores the start time and sets the `ran_cmd` flag.
- Extracts **in the shell**, with no subprocess: the first word (`w1`), the second word (`w2`), and the `rmrf` flag (zsh: `${(z)1}`; bash 3.2: `read -r -a` on the command string). Leading `sudo`, `command`, `env` and `VAR=value` assignments are skipped when picking `w1`. `w1` (and `w2`) are kept only when the shell recognises `w1` as a command, alias, function, builtin or keyword (zsh: `$+commands` etc. / `whence`; bash: `type -t`), checked in `preexec` with no subprocess; otherwise both are empty. `w2` is passed only when `w1` is `git` and `w2` is `commit` or `push`; otherwise it is empty. When the command exits 127 (command not found, e.g. a password typed by mistake), `w1` and `w2` are sent empty. The full command string is **never** passed to a process: argv is readable by every user on a shared machine.
- Stores the idle gap (`now - last_prompt_time`).

`precmd`:
1. `local ec=$?` is the **first** statement. Every later step uses `$ec`, never `$?`.
2. If `ran_cmd` is unset (empty Enter): re-print the last segment unchanged. No `record`, no `prompt` call.
3. Otherwise start `goblin record --exit $ec … &!` (zsh) / `( goblin record … & )` (bash), with stdin, stdout and stderr all set to `/dev/null`.
4. `out=$(goblin prompt --shell … --exit $ec --w1 … --idle-s …)` with stderr to `/dev/null`; line 1 goes to `GOBLIN_SEGMENT`, line 2 to the exported `GOBLIN_SEGMENT_PLAIN`. On failure or empty output, both are empty.
5. Apply placement (section 4), clear `ran_cmd`, store `last_prompt_time`.
6. Finish with `return $ec` so later hooks and the user's prompt code still see the original `$?`.

If `goblin` is not on `PATH` when `init` output runs, the hook defines nothing and prints nothing.

### 5.2 State

`${XDG_STATE_HOME:-~/.local/state}/prompt-goblin/state.json` holds: mood, mood age (prompts), last prompt time, counters, last segment. It is **written only by `goblin prompt`** and the explicit commands (`pet`, `feed`, `sleep`), atomically (write a temp file in the same folder, then `os.replace`). Concurrent writes from two shells are last-writer-wins; that is acceptable for a pet. A missing or corrupt file is treated as default state and rewritten.

### 5.3 Config cache

`goblin prompt` never parses TOML. `goblin record` (background) checks the mtime of `config.toml` and, when it has changed, writes `config.cache.json` next to the state file. `goblin prompt` reads only that JSON (defaults if missing). Config changes therefore take effect from the second prompt after saving.

### 5.4 Commit detection (in `record`, background)

- Triggers when exit is 0 and either `w1 == "git"` and `w2 == "commit"`, or `w1` is in `commit_aliases`. The love mood is decided in `prompt` from the same words, with no git call.
- `record` runs, in the shell's working directory:
  - `git log -1 --format=%h%x00%s` (short hash, 7+ chars as git chooses, and the subject line)
  - `git rev-parse --show-toplevel --abbrev-ref HEAD` (the repo is the basename of the toplevel)
- Detached HEAD gives `branch = "HEAD"`. `git commit --amend` emits a new `commit` event with the new hash.
- Not caught in v1: `git -C dir commit`, git config aliases (`git ci`), compound commands. Documented as known gaps.

### 5.5 norminette

`w1 == "norminette"`: exit 0 → `ok: true`, non-zero → `ok: false` plus the panic mood. `errors` is always `null` in v1, because the hook cannot see command output. A v1.1 `goblin norm` wrapper may fill it.

### 5.6 Optional (v1.1)

`goblin install-git-hook` installs a post-commit hook into a **specific repo** (never the global `core.hooksPath` without asking, because it would override existing hooks) so commits from IDEs are caught too. It must chain an existing post-commit hook.

## 6. Shared event log (contract v1)

This section is identical in all three SOWs. Change it in all three at once.

- **Path:** `$USELESS_FRIENDS_EVENTS` if set, else `${XDG_DATA_HOME:-~/.local/share}/useless-friends/events.jsonl`.
- **Permissions:** writers create the folder with mode `0700` and the file with `0600` (commit messages and repo names are private on shared machines).
- **Format:** JSON Lines, UTF-8, one event per line:

```json
{"v":1,"ts":"2026-12-09T21:40:00+01:00","source":"prompt-goblin","event":"commit","data":{"repo":"libft","branch":"main","hash":"3f2a9c1","message":"fix: leak in ft_split"}}
```

| event | data | Writer |
| --- | --- | --- |
| `commit` | `repo`, `branch` (`"HEAD"` when detached), `hash` (short, as `git log --format=%h`), `message` (subject line; `null` when `log_commit_messages = false`) | prompt-goblin |
| `command` | `name` (first word only; `null` when the shell did not recognise it as a command, which includes every exit 127), `exit_code`, `duration_ms` | prompt-goblin |
| `mood` | `mood` | prompt-goblin (only when it changes) |
| `norminette` | `ok` (bool), `errors` (int or null; always null in prompt-goblin v1) | prompt-goblin |
| `garden` | `stage` (int), `health` (0..1), `change` (`"grow"` \| `"wilt"` \| `"replant"`), `x`, `y` (int or null: widget centre on the desktop), `screen` (str or null) | commit-garden (v1.1) |

- **Writing:** open with `O_APPEND` and write each line in **one** `write()` of under 4 KB, so appends from parallel shells stay whole on local filesystems. Writers truncate `message` so the line fits. Create the folder if it's missing. Appends take no lock.
- **NFS caveat:** `O_APPEND` is not atomic on NFS (common for 42 home folders), so lines may rarely interleave there. Readers must already skip malformed lines; no further guarantee.
- **Size / trim:** when the file passes 1 MB, a writer takes an exclusive `flock` on `events.jsonl.lock` (non-blocking; if it is busy, skip the trim), **re-checks the size under the lock**, copies the last 2,000 lines to a temp file in the same folder, and `os.replace`s it over the log. Lines appended to the old file during the copy may be lost; that is accepted.
- **Reading:**
  - Readers must skip malformed lines, unknown events and unknown fields, and ignore lines whose `v` is greater than they support.
  - Readers that follow the file keep `(inode, offset)`. If the inode changes or the size drops below the offset, the file was trimmed: re-read from the start and de-duplicate by `(ts, source, event, data)`.
  - **The log is a stream, not storage.** `command` events can fill 2,000 lines in about a day, so readers must keep whatever history they need (commit-garden: its own garden state) and must not expect old events to still be there.
- **Clock:** `ts` is local time with offset, ISO 8601, seconds precision (`datetime.now().astimezone().isoformat(timespec="seconds")`).

## 7. Performance and safety requirements

- `goblin prompt` must return in **< 50 ms** at p95 on the 42 machines. Standard library only, lazy imports, no git calls, no TOML parsing in the prompt path.
- **Measured in milestone 1, on a real 42 machine** (a venv on an NFS home can blow the budget on start-up alone). If p95 ≥ 50 ms, switch to the fallback design before milestone 2: `record` (background) computes and writes the segment to a file, and the hook reads it with `$(<file)` (zsh) / `read` (bash) with no Python in the prompt path. This brings back a one-prompt lag for command-specific moods, which is then accepted and documented.
- `goblin record` runs in the background and must never print to the terminal (all three standard streams set to `/dev/null`; no job-control messages).
- If anything fails (missing Python, missing `goblin`, broken state or config cache), the hook prints nothing and the normal prompt still works. Python entry points catch every exception at the top and exit 0 with no output (only `GOBLIN_DEBUG=1` prints the traceback to stderr, for developers). Never raise into the shell.
- The hook must not change `$?` for the user's own prompt code, must chain existing `precmd`/`preexec`/`PROMPT_COMMAND` and must not change user shell options.

## 8. Privacy

- No process ever receives the full command line (argv is visible to other users). Only `w1`, `w2` (for `git commit`/`git push` only) and the `rmrf` flag leave the shell; when the first word is not a recognised command (a typo, a password typed by mistake), not even those words.
- `command` events store only the **first word** (`make`, `git`), never arguments, and `null` when the first word was not a recognised command.
- Commit subjects are stored. `log_commit_messages = false` stores `message: null`.
- Event log `0600`, folder `0700`. State and config folders are created as `0700`.
- Everything stays local. No network code at all.

## 9. Configuration

`${XDG_CONFIG_HOME:-~/.config}/prompt-goblin/config.toml`, read only by `record`/`doctor`/`status` (`tomllib` on 3.11+, otherwise a tiny built-in parser for the flat keys below; no `tomli` dependency). Compiled to `config.cache.json` for `prompt` (5.3).

```toml
idle_minutes = 10        # a decimal such as 0.5 is allowed
mood_decay_prompts = 3
commit_aliases = ["gc", "gcm"]
happy_commands = ["make", "cc", "gcc", "pytest", "norminette"]
log_commit_messages = true
events = true            # set false to stop writing the shared log
color = true
show_exit_badge = true
```

Placement is chosen with the `GOBLIN_PLACEMENT` env var (`default` | `none`) before the `eval`, because it has to be known when the hook is installed.

## 10. Repo layout

```
prompt-goblin/
  pyproject.toml          # entry point: goblin = prompt_goblin.cli:main
  src/prompt_goblin/
    cli.py                # argparse, subcommands, top-level catch-all
    hooks/zsh.sh, bash.sh # emitted by `goblin init`
    hooks/bash-preexec.sh # vendored, MIT
    mood.py               # pure mood engine (no I/O): precedence, decay, idle, signals
    state.py              # atomic JSON state + config cache
    config.py             # TOML read (tomllib / tiny fallback) → cache
    events.py             # shared log writer (contract v1), permissions, locked trim
    gitinfo.py            # commit detection
    faces.py              # faces and colours (data)
  tests/
  README.md               # install, screenshots, framework recipes, event contract, known gaps
  LICENSE                 # MIT (+ bash-preexec notice)
```

## 11. Testing

- **Unit (pytest):** mood engine (precedence, decay, idle, snort, signal exits, `rm` flag forms); event line format, size cap and message truncation; locked trim with concurrent appenders; atomic state writes; config parsing and the cache; file permissions.
- **Hook tests:** drive **interactive shells through a pty** (`pexpect`); `zsh -i -c` never draws a prompt, so it doesn't run `precmd`. Check that the segment appears, `$?` is preserved for a later `precmd`, existing hooks and `PROMPT_COMMAND` (string and array) still run, empty Enter changes nothing, and the full command line never appears in any `goblin` argv (stub `goblin` that logs its argv).
- **Timing test:** `goblin prompt` p95 under 50 ms (skipped in CI if the runner is noisy; required on a 42 machine in milestone 1).
- **Manual matrix:** zsh on macOS, bash 3.2 on macOS, zsh and bash on a 42 machine (including two shells committing at once on the NFS home), bash on WSL.
- CI: GitHub Actions on ubuntu-latest (with `apt install zsh`) and macos-latest (which ships bash 3.2).

## 12. Deliverables and acceptance criteria

1. `pipx install .` then `eval "$(goblin init zsh)"` shows the goblin in a fresh shell. The same with bash.
2. `false` → sad face and `[1]` **on the very next prompt**; `true` → mood decays back to ok within the configured number of prompts. Empty Enter changes neither.
3. `norminette` failing → panic face on the next prompt and a `norminette` event with `errors: null`.
4. `git commit -m "x"` in a repo → love face on the next prompt and a valid `commit` event (short hash) in the log.
5. Sitting at a zsh prompt for `idle_minutes` → the goblin falls asleep without a keypress; the next command's prompt shows snort once. In bash: the snort after an idle gap. Ten minutes inside `vim` → no sleepy and no snort.
6. Two shells committing at once → two intact lines in the log (local disk; best effort on NFS).
7. Deleting the state file, the config cache or the log → no error, all recreated (log `0600`).
8. `ps` during a command never shows its arguments in any `goblin` process.
9. `goblin prompt` p95 < 50 ms on a 42 machine, or the fallback design from section 7 is in place.
10. README with GIF, install steps for all three platforms, prompt framework recipes, known gaps, and the event contract.

## 13. Milestones

1. Mood engine, `state.py` and `goblin prompt` with the zsh hook (macOS). **Timing measured on a 42 machine; Python version checked.** Go/no-go on the fallback design.
2. bash hook (bash-preexec), `goblin record`, state, decay, idle (zsh live sleep, snort in both shells).
3. Shared event log (permissions, locked trim) plus commit and norminette detection.
4. Config and its cache, `doctor`, tests (pty hooks), CI, README.
5. (v1.1) Optional per-repo git hook, `goblin norm` wrapper for error counts, goblin glance toward the plant widget from `garden` events (`change`, `x`, `y`, `screen`; no garden glyph in the prompt).

## 14. Risks

| Risk | Mitigation |
| --- | --- |
| Python start-up makes the prompt slow (NFS venv) | Measure in milestone 1. Standard library only, lazy imports, no TOML or git in `prompt`. Fallback: background-rendered segment read by the shell (section 7). |
| Conflicts with prompt frameworks | Only expose `$GOBLIN_SEGMENT`; default RPROMPT/prefix placement can be turned off; README recipes for oh-my-zsh, starship, p10k. |
| bash `DEBUG` trap clashes with other tools | Use bash-preexec (vendored, or the user's copy if loaded) instead of our own trap. |
| User already uses `TMOUT`/`TRAPALRM` in zsh | Detect it and turn off live sleep; snort still works. |
| Old Python on 42 machines | Check in milestone 1; avoid 3.10+ syntax. |
| Shared machines leak private data | No full command lines in argv; `0600`/`0700` files. |
| Log lines interleave on NFS | Readers skip malformed lines; documented as best effort. |
| Commits missed (compound commands, `git -C`, git aliases, IDEs) | Documented gaps in v1; per-repo post-commit hook in v1.1. |
