# prompt-goblin: design (for SOW rev. 2)

Source of truth: `00_brief/SOW.md` rev. 2. Section numbers (§) refer to it. When this design and the SOW disagree, the SOW wins, unless the difference is listed under "Deviations" (§D below) and the owner approves it.

## 1. Goal and non-goals

**Goal:** a pipx-installable, stdlib-only Python package (`goblin` CLI) plus zsh and bash hook scripts. They show a mood face segment in the prompt, keep one global mood in `state.json` and append to the shared `useless-friends` event log (contract v1, §6).

**Non-goals (v1):** everything in §2, plus the v1.1 items in §5.6 and milestone 5. That means no git hook, no `goblin norm`, no garden glyph, no fish/PowerShell, no network and no full command lines anywhere.

## 2. Modules (matches §10)

```
pyproject.toml                      setuptools, src layout, entry point goblin = prompt_goblin.cli:main,
                                    package-data hooks/*.sh, extras dev = [pytest, pexpect]
src/prompt_goblin/__init__.py       EMPTY (no version lookup, no importlib.metadata: hot path)
src/prompt_goblin/cli.py            dispatch, fast `prompt` path, argparse for the rest, catch-all
src/prompt_goblin/mood.py           pure engine; no I/O, no imports beyond builtins
src/prompt_goblin/faces.py          face/colour table (data) + segment rendering/escaping
src/prompt_goblin/state.py          paths, DEFAULT_CONFIG, atomic state.json, config cache read/write
src/prompt_goblin/config.py         config.toml read (tomllib >= 3.11, else tiny flat parser) -> cache
src/prompt_goblin/events.py         contract-v1 writer: line build, O_APPEND write, perms, locked trim, tail read
src/prompt_goblin/gitinfo.py        commit detection (subprocess git); imported only by `record`
src/prompt_goblin/hooks/zsh.sh      zsh hook (add-zsh-hook, TMOUT/TRAPALRM)
src/prompt_goblin/hooks/bash.sh     bash hook (bash-preexec functions arrays)
src/prompt_goblin/hooks/bash-preexec.sh   vendored, MIT, pinned release >= 0.5.0 (array PROMPT_COMMAND)
tests/                              pytest; tests/shellpty.py = pexpect helper shared by hook tests
README.md, LICENSE                  MIT + bash-preexec notice
.github/workflows/ci.yml            ubuntu-latest (+apt zsh), macos-latest
```

Python style for all modules: **3.9 syntax, and stay 3.8-compatible where it costs nothing.** Use `from __future__ import annotations` at the top of every module. Use `typing` names only under `TYPE_CHECKING = False` / `if TYPE_CHECKING:` (this trick avoids importing `typing` at runtime). Do not use `match`, `X | Y`, `str.removeprefix`, `dict |` or `functools.cache`. If the 42 machine check (T02) shows 3.8, the only change is `requires-python`.

### 2.1 Hot-path import rule (`goblin prompt`)

`goblin prompt` may import only: `sys`, `os`, `time`, `json`, `prompt_goblin.cli`, `.mood`, `.faces`, `.state`, plus `.events` **lazily, and only when the mood changed** (one append, no trim).

It must **not** import `argparse`, `subprocess`, `tomllib`, `typing`, `dataclasses`, `inspect`, `tempfile`, `shutil`, `datetime` (except through `.events` on a mood change), `fcntl`, `.config` or `.gitinfo`.

This is enforced by `tests/test_hotpath.py`. It runs `cli.main(["prompt", ...])` in a fresh `python3 -I` subprocess, dumps `sys.modules` and asserts that none of the forbidden names are present. A second case checks the mood-change run, where only `datetime` is added.

Consequences:
- `cli.main` checks `argv[0] == "prompt"` **before** importing argparse and uses a hand-written parser.
- `mood.py` uses plain classes with `__slots__` instead of dataclasses or NamedTuple.
- State is written with `os.open(tmp, O_CREAT|O_EXCL|O_WRONLY, 0o600)` + `os.replace`, not `tempfile`.

## 3. Public interfaces

Annotations are strings (future import). `Optional`/`List`/`Dict` come from typing under TYPE_CHECKING only.

### 3.1 mood.py (pure)

```python
MOODS = ("ok", "happy", "love", "sad", "panic", "sleepy", "snort")
PRECEDENCE = ("panic", "sad", "love", "happy", "ok")
SIGNAL_EXITS = frozenset({130, 146, 148})

class Cfg:          # __slots__: idle_s, decay_prompts, happy_commands, commit_aliases, show_exit_badge
    def __init__(self, idle_s: float, decay_prompts: int, happy_commands: frozenset,
                 commit_aliases: frozenset, show_exit_badge: bool) -> None: ...
    @classmethod
    def from_dict(cls, d: dict) -> "Cfg": ...     # d = config cache dict; idle_s = idle_minutes*60

class Cmd:          # __slots__: exit_code, w1, w2, rmrf
    def __init__(self, exit_code: int, w1: str, w2: str, rmrf: bool) -> None: ...

class Result:       # __slots__: mood, mood_age, display, badge, changed
    ...             # mood/mood_age = new persisted state; display = mood to render (may be snort/sleepy)

def classify(cmd: Cmd, cfg: Cfg) -> str            # trigger mood or "ok"; ignores signal exits (caller)
def badge_for(exit_code: int, show: bool) -> "Optional[int]"
def step(prev_mood: str, prev_age: int, cmd: "Optional[Cmd]", idle_s: float, cfg: Cfg) -> Result
def force(mood: str) -> Result                     # pet/feed -> love, sleep -> sleepy; age 0, changed=True
```

### 3.2 faces.py (data + rendering)

```python
FACES: dict          # mood -> {"face": "(^ v ^)", "color": "32"}  (SGR params; table from §4)
PET_LINES: tuple     # cute lines for `goblin pet`; FEED_LINES likewise
def escape_text(text: str, shell: str) -> str        # zsh: % -> %%; bash: \ -> \\, $ -> \$, ` -> \`
def render(display: str, badge: "Optional[int]", shell: str, color: bool) -> str
def render_plain(display: str, badge: "Optional[int]") -> str   # no colour, no wrappers (GOBLIN_SEGMENT_PLAIN, status, state)
```

`render` returns `"[2] (; _ ;)"`-like text. The badge comes first, followed by one space. With colour on, each coloured run is wrapped as `%{ESC[..m%}text%{ESC[0m%}` (zsh) or `\[ESC[..m\]text\[ESC[0m\]` (bash). ESC is the literal `\x1b`. Text is escaped before it is wrapped. An unknown mood falls back to `ok`, and an unknown shell is treated as bash.

### 3.3 state.py

```python
DEFAULT_CONFIG: dict   # {"idle_minutes":10,"mood_decay_prompts":3,"commit_aliases":["gc","gcm"],
                       #  "happy_commands":["make","cc","gcc","pytest","norminette"],
                       #  "log_commit_messages":True,"events":True,"color":True,"show_exit_badge":True}
DEFAULT_STATE: dict
def state_dir() -> str          # ${XDG_STATE_HOME:-~/.local/state}/prompt-goblin (relative XDG ignored)
def state_path() -> str
def cache_path() -> str         # <state_dir>/config.cache.json
def ensure_private_dir(path: str) -> None      # makedirs; chmod 0700 if we created it
def atomic_write_json(path: str, obj: dict) -> None
def load_state() -> dict        # DEFAULT_STATE merged; missing/corrupt/wrong types -> defaults
def save_state(st: dict) -> None
def read_config_cache() -> dict # DEFAULT_CONFIG overlaid with valid cache keys; never raises
def write_config_cache(cfg: dict) -> None
```

### 3.4 config.py (never imported by `prompt`)

```python
def config_path() -> str                         # ${XDG_CONFIG_HOME:-~/.config}/prompt-goblin/config.toml
def parse_flat_toml(text: str) -> dict           # fallback parser; raises ValueError on bad line
def validate(raw: dict) -> dict                  # DEFAULT_CONFIG overlaid with valid keys only
def load_config(path: "Optional[str]" = None) -> dict   # tomllib if available else fallback; bad file -> defaults
def refresh_cache(force: bool = False) -> dict   # rewrite cache when source stamp differs; returns config
```

Fallback parser scope: blank lines; `#` comments (outside strings); `key = value`, where the value is an int, a float, `true`/`false`, a basic `"string"` (escapes `\" \\ \n \t`), or a one-line array of strings. Section headers are rejected. Unknown keys are ignored.

`validate` rules: `idle_minutes` is a number > 0 (a float is allowed so tests can use 0.05 = 3 s). `mood_decay_prompts` is an int >= 1. Lists must contain strings. Flags must be bools. An invalid value falls back to that key's default.

### 3.5 events.py

```python
SOURCE = "prompt-goblin"; MAX_LINE_BYTES = 4095; TRIM_AT_BYTES = 1_048_576; KEEP_LINES = 2000
def events_path() -> str          # $USELESS_FRIENDS_EVENTS or ${XDG_DATA_HOME:-~/.local/share}/useless-friends/events.jsonl
def now_ts() -> str               # datetime.now().astimezone().isoformat(timespec="seconds")
def make_line(event: str, data: dict, ts: "Optional[str]" = None) -> "Optional[bytes]"
def append_event(event: str, data: dict, path: "Optional[str]" = None) -> bool
def maybe_trim(path: "Optional[str]" = None) -> bool     # True if trimmed
def read_recent(n: int, path: "Optional[str]" = None) -> list   # last n valid prompt-goblin events (status)
```

### 3.6 gitinfo.py

```python
def is_commit(w1: str, w2: str, exit_code: int, aliases: "List[str]") -> bool
def head_commit(cwd: "Optional[str]" = None, timeout: float = 2.0) -> "Optional[dict]"
    # {"repo": basename(toplevel), "branch": abbrev-ref ("HEAD" if detached), "hash": %h, "message": %s}
    # None if git is missing, it is not a repo, timeout, non-zero exit, or output is malformed
```

### 3.7 cli.py

```python
def main(argv: "Optional[list]" = None) -> int    # console entry; ALWAYS returns 0
def parse_prompt_args(argv: list) -> dict          # hand parser: --flag=value and --flag value; unknown ignored
def cmd_prompt(opts: dict) -> None
def cmd_record(ns) -> None
def cmd_init(shell: str) -> None
def cmd_pet() -> None; def cmd_feed() -> None; def cmd_sleep() -> None
def cmd_status() -> None
def cmd_doctor() -> None
```

CLI surface (§4 CLI plus one addition, see §D):

```
goblin init {zsh,bash}
goblin prompt --shell={zsh,bash} [--exit=N --w1=W --w2=W] [--rmrf] [--idle-s=S] [--no-cmd]
goblin record --exit=N --w1=W --w2=W --duration=MS
goblin pet | feed | sleep | status | doctor
```

The hooks always use the `--flag=value` form, so a word that starts with `-` cannot be mistaken for a flag. The fast parser also takes the next token verbatim.

## 4. Data shapes

### 4.1 state.json (`<state_dir>/state.json`, file 0600, folder 0700)

```json
{"v":1,"mood":"sad","mood_age":0,"last_prompt_ts":1765312800.5,
 "counters":{"commands":12,"fails":3,"commits":1,"pets":2},
 "last_segment":"[1] (; _ ;)"}
```

`mood` is one of ok/happy/love/sad/panic/sleepy. Snort is never persisted. `last_segment` is plain text, used only by `status`. The shell keeps its own escaped copy for empty Enter. `v` is a newer number or the file is corrupt -> it is treated as default state and rewritten on the next write.

### 4.2 config.cache.json (`<state_dir>/config.cache.json`)

```json
{"v":1,"source":{"mtime_ns":1765312000000000000,"size":214},
 "idle_minutes":10,"mood_decay_prompts":3,"commit_aliases":["gc","gcm"],
 "happy_commands":["make","cc","gcc","pytest","norminette"],
 "log_commit_messages":true,"events":true,"color":true,"show_exit_badge":true}
```

`source` is `null` when there is no config.toml. `refresh_cache` rewrites the cache when the cache is missing or corrupt, or when `(mtime_ns, size)` of config.toml differs from `source`. Using `(mtime_ns, size)` instead of mtime alone catches same-second edits on coarse filesystems.

### 4.3 Event lines (contract v1, one compact JSON object + `\n`, UTF-8, `ensure_ascii=False`, `separators=(",",":")`)

```
{"v":1,"ts":"2026-12-09T21:40:00+01:00","source":"prompt-goblin","event":"command","data":{"name":"make","exit_code":2,"duration_ms":5300}}
{"v":1,"ts":"…","source":"prompt-goblin","event":"norminette","data":{"ok":false,"errors":null}}
{"v":1,"ts":"…","source":"prompt-goblin","event":"commit","data":{"repo":"libft","branch":"main","hash":"3f2a9c1","message":"fix: leak in ft_split"}}
{"v":1,"ts":"…","source":"prompt-goblin","event":"mood","data":{"mood":"panic"}}
```

- `command.name` = w1, capped at 64 chars; **`null` when exit is 127** (Q1: a mistyped secret must not be logged). `exit_code` and `duration_ms` are ints. A command event is written for every real command, including signal exits.
- `commit.message` = the subject, or `null` when `log_commit_messages` is false. If the line is over 4095 bytes, the message is cut (on a UTF-8 boundary) until the line fits. If it still doesn't fit, the event is dropped.
- `mood` is written only when the **persisted** mood changes (§5.6). Display-only snort and live sleepy produce no mood event (decision Q4).
- With `events = false`, nothing is written by any command.

## 5. Mood engine (`mood.step`)

Inputs: the previous persisted `(mood, age)`, an optional `Cmd`, the idle gap in seconds measured by the shell, and `Cfg`.
Outputs: `Result(mood, mood_age, display, badge, changed)`.

```
step(prev_mood, prev_age, cmd, idle_s, cfg):
  if cmd is None:                                   # --no-cmd: first prompt of a shell, or zsh TRAPALRM tick
      display = "sleepy" if idle_s >= cfg.idle_s else prev_mood
      return Result(prev_mood, prev_age, display, badge=None, changed=False)
  if cmd.exit_code in SIGNAL_EXITS:                 # 130/146/148: no mood change, no decay, no badge
      return Result(prev_mood, prev_age, prev_mood, None, False)
  badge = badge_for(cmd.exit_code, cfg.show_exit_badge)   # non-zero -> int, else None
  if cmd.w1 == "goblin":                            # own commands are neutral (see 5.4)
      return Result(prev_mood, prev_age, prev_mood, badge, False)
  woke = idle_s >= cfg.idle_s or prev_mood == "sleepy"
  trig = classify(cmd, cfg)
  if trig != "ok":            mood, age = trig, 0
  elif prev_mood == "sleepy": mood, age = "ok", 0
  else:
      age = prev_age + 1
      mood, age = (prev_mood, age) if age < cfg.decay_prompts else ("ok", 0)
  display = "snort" if woke and trig in ("ok", "happy", "love") else mood   # Q3: panic/sad win
  return Result(mood, age, display, badge, changed = mood != prev_mood)

classify(cmd, cfg):                                 # precedence panic > sad > love > happy > ok
  c = cmd.exit_code
  if cmd.rmrf or c == 139 or (cmd.w1 == "norminette" and c != 0): return "panic"
  if c != 0:                                                     return "sad"   # incl. 127 (w1 empty), >128 except 139
  if (cmd.w1 == "git" and cmd.w2 == "commit") or cmd.w1 in cfg.commit_aliases: return "love"
  if cmd.w1 in cfg.happy_commands or (cmd.w1 == "git" and cmd.w2 == "push"):   return "happy"
  return "ok"
```

### 5.1 Precedence
Precedence is the order of the checks in `classify`. `rm -rf` is panic whatever its exit code. A failed `git commit` is sad. `norminette` with exit 0 is happy (it is in the default `happy_commands`).

### 5.2 Decay
A triggered mood starts at age 0. Each later real-command prompt that triggers nothing adds 1 to the age. When `age >= mood_decay_prompts` the mood becomes `ok`. With the default of 3, the mood is visible on the trigger prompt and the next 2 prompts, and the 3rd `true` shows ok (AC2). Re-triggering resets the age. Empty Enter never reaches `step`, because the hook does not call `prompt` (§6).

### 5.3 Idle and snort
The shell measures `idle_s` = preexec time minus the time the last prompt was drawn, so time spent inside a command never counts. On the first real-command prompt after a gap >= `idle_minutes`, or after the persisted mood was sleepy (`goblin sleep`), the display is `snort`. The command's own mood is always computed and **persisted** (age 0 if triggered). Decision Q3: if that mood is panic or sad, it is displayed at once and **no snort** is shown; otherwise (ok/happy/love) the display is `snort` for this one prompt and the mood shows on the next prompt. Either way the wake is consumed: `idle_s` belongs to this command only and a persisted sleepy is replaced, so there is never a later snort.

### 5.4 Own commands are neutral
After `goblin sleep`, the very next precmd runs with w1=`goblin`. Without special handling, that prompt would wake the goblin into snort straight away. After `goblin pet` it would count a decay step. So any `w1 == "goblin"` renders the current state unchanged. Side effect: idling and then running `goblin status` gives no snort (documented).

### 5.5 rm -rf detection
Detection happens in the shell (§6.3), because arguments never leave the shell. The engine only receives `rmrf: bool`. The table of rm forms is tested against the shell functions directly (§10).

### 5.6 Live sleepy (zsh)
TRAPALRM calls `prompt --no-cmd --idle-s=<large>`, so the display is sleepy. Nothing is persisted, and it is per shell. `goblin sleep` persists `sleepy` globally, so every shell shows sleepy on its next `--no-cmd` render and snort after its next real command.

## 6. Hook control flow

Shared rules:
- `init` prints nothing and defines nothing when `goblin` is not on PATH (`command -v goblin` guard at the top of the emitted script).
- `init` also prepends baked values: `__GOBLIN_IDLE_S=<round(idle_minutes*60), min 1>` and `__GOBLIN_PLACEMENT=${GOBLIN_PLACEMENT:-default}`.
- Every goblin call has stdin from `/dev/null` and stderr to `/dev/null`, and `record` also has stdout to `/dev/null`.
- The only data that leaves the shell is the exit code, w1 (max 64 chars), w2, the rmrf flag, the idle seconds and the duration.
- **Exit 127 (Q1):** precmd clears w1 and w2 before calling `record` and `prompt`, so a password typed at the prompt by mistake never reaches argv or the log. The engine sees exit 127 with an empty w1 → sad; `record` writes `name: null`.
- **Output protocol:** `prompt` prints two lines: the shell-escaped segment, `\n`, then the plain segment (no colour, no wrappers). `__goblin_set "$out"` splits them into `GOBLIN_SEGMENT` and the exported `GOBLIN_SEGMENT_PLAIN` (Q6, for starship) using parameter expansion only. Empty output empties both.
- **w2 is passed only when `w1 == git` and w2 is `commit` or `push`; otherwise it is empty.** That is the only use of w2 (§5.4 love, happy). This stops `export TOKEN=…` from leaking `TOKEN=…` into argv (§D).

### 6.1 zsh (`hooks/zsh.sh`)

```zsh
[[ -o interactive ]] || return 0
command -v goblin >/dev/null 2>&1 || return 0
zmodload zsh/datetime 2>/dev/null || return 0           # EPOCHSECONDS, EPOCHREALTIME
autoload -Uz add-zsh-hook
export GOBLIN_HOOK=1 GOBLIN_HOOK_SHELL=zsh GOBLIN_SEGMENT_PLAIN=
typeset -g GOBLIN_SEGMENT= __goblin_ran= __goblin_started= __goblin_w1= __goblin_w2= __goblin_rmrf=
typeset -g __goblin_t0= __goblin_idle=0 __goblin_last=$EPOCHSECONDS __goblin_prev= __goblin_asleep=

__goblin_split() {                     # $1 = typed line; no subprocess
  local -a w; w=(${(z)1}); local i=1 x
  while (( i <= $#w )); do x=${(Q)w[i]}
    case $x in sudo|command|env|[A-Za-z_]*=*) (( i++ ));; *) break;; esac; done
  __goblin_w1=${${(Q)w[i]}##*/}; __goblin_w1=${__goblin_w1[1,64]}
  x=${(Q)w[i+1]}; __goblin_w2=
  [[ $__goblin_w1 == git && ( $x == commit || $x == push ) ]] && __goblin_w2=$x
  __goblin_rmrf=; [[ $__goblin_w1 == rm ]] || return 0
  local r= f= j=$i
  while (( ++j <= $#w )); do ...; done   # flag scan of 6.3 over ${(Q)w[j]}
  [[ -n $r && -n $f ]] && __goblin_rmrf=1
}
__goblin_set() { GOBLIN_SEGMENT=${1%%$'\n'*}; GOBLIN_SEGMENT_PLAIN=${1#*$'\n'}; }   # same body in bash
__goblin_preexec() { __goblin_split "$1"; __goblin_ran=1; __goblin_t0=$EPOCHREALTIME
                     __goblin_idle=$(( EPOCHSECONDS - __goblin_last )); }
__goblin_apply() {                     # placement, never duplicated
  [[ $__GOBLIN_PLACEMENT == none ]] && return 0
  local rest=$RPROMPT; [[ -n $__goblin_prev ]] && rest=${rest/"$__goblin_prev"/}
  __goblin_prev=${GOBLIN_SEGMENT:+$GOBLIN_SEGMENT }; RPROMPT=$__goblin_prev$rest; }
__goblin_precmd() {
  local ec=$?                                            # FIRST statement
  if [[ -z $__goblin_ran ]]; then                        # empty Enter (or first prompt)
    if [[ -z $__goblin_started ]]; then __goblin_started=1
      __goblin_set "$(command goblin prompt --shell=zsh --no-cmd </dev/null 2>/dev/null)"
      __goblin_last=$EPOCHSECONDS; fi
    __goblin_apply; return $ec; fi
  local -i ms; (( ms = (EPOCHREALTIME - __goblin_t0) * 1000 ))
  (( ec == 127 )) && __goblin_w1= __goblin_w2=           # Q1
  command goblin record --exit=$ec --w1=$__goblin_w1 --w2=$__goblin_w2 --duration=$ms \
      </dev/null >/dev/null 2>&1 &!
  __goblin_set "$(command goblin prompt --shell=zsh --exit=$ec --w1=$__goblin_w1 \
      --w2=$__goblin_w2 ${__goblin_rmrf:+--rmrf} --idle-s=$__goblin_idle </dev/null 2>/dev/null)"
  __goblin_ran= __goblin_asleep=; __goblin_last=$EPOCHSECONDS; __goblin_apply
  return $ec
}
add-zsh-hook preexec __goblin_preexec
add-zsh-hook precmd  __goblin_precmd
# live sleep: only if the user has neither TMOUT nor TRAPALRM nor `trap … ALRM`
if (( ! ${+TMOUT} )) && (( ! ${+functions[TRAPALRM]} )) && [[ -z $(trap -p ALRM 2>/dev/null) ]]; then
  TMOUT=$__GOBLIN_IDLE_S
  TRAPALRM() {
    [[ -n $__goblin_asleep ]] && return 0                # idempotent: TMOUT re-arms every period
    __goblin_asleep=1
    local out; out=$(command goblin prompt --shell=zsh --no-cmd --idle-s=$__GOBLIN_IDLE_S </dev/null 2>/dev/null) \
      || return 0; __goblin_set "$out"
    __goblin_apply; zle && zle reset-prompt; return 0    # never non-zero (would act as the signal)
  }
fi
```

Notes:
- `$(trap -p ALRM)` runs at init time only, which is not the prompt path. The implementer may replace it with a non-forking check (`${(k)functions}`/`trap` output parsing) if one exists. Init time does not count toward the 50 ms budget.
- `return $ec` keeps `$?` for hooks that run after ours.
- The hook never runs `setopt`/`unsetopt`. `(z)`/`(Q)` flags and `${x/"$y"/}` work without `prompt_subst` or `extendedglob`.
- A user who sets TMOUT *after* our eval overrides ours, and our TRAPALRM would then swallow their auto-logout. The README says "put the eval last". Risk R4.

### 6.2 bash (`hooks/bash.sh`, emitted after the guarded bash-preexec)

`goblin init bash` prints:
1. the guard: `[[ $- == *i* ]] || return 0; command -v goblin >/dev/null 2>&1 || return 0`
2. `if [[ -z "${bash_preexec_imported:-}${__bp_imported:-}" ]]; then` followed by the vendored `bash-preexec.sh` verbatim, then `fi`. This way the user's own copy wins if it is already loaded. bash-preexec sets the guard variable itself, so a copy the user loads later turns into a no-op.
3. `bash.sh`:

```bash
export GOBLIN_HOOK=1 GOBLIN_HOOK_SHELL=bash GOBLIN_SEGMENT_PLAIN=
GOBLIN_SEGMENT=; __goblin_ran=; __goblin_started=; __goblin_prev=; __goblin_last=$SECONDS
__goblin_now_ms() {                                    # no subprocess, no float math
  if [[ -n ${EPOCHREALTIME:-} ]]; then local t=${EPOCHREALTIME//[!0-9]/}; REPLY=$(( 10#$t / 1000 ))
  else REPLY=$(( SECONDS * 1000 )); fi; }             # bash < 5: 1 s resolution (documented)
__goblin_split() {                                     # bash 3.2 safe
  local IFS=$' \t\n'; local -a w; read -r -a w <<< "$1"   # first line only; quotes stay in tokens
  local i=0 n=${#w[@]} x
  while (( i < n )); do x=${w[i]}
    case $x in sudo|command|env|[A-Za-z_]*=*) i=$((i+1));; *) break;; esac; done
  x=${w[i]}; x=${x#[\"\']}; x=${x%[\"\']}; x=${x##*/}; __goblin_w1=${x:0:64}
  x=${w[i+1]}; x=${x#[\"\']}; x=${x%[\"\']}; __goblin_w2=
  [[ $__goblin_w1 == git && ( $x == commit || $x == push ) ]] && __goblin_w2=$x
  __goblin_rmrf=  # same flag scan as 6.3 when w1 == rm
}
__goblin_preexec() { __goblin_split "$1"; __goblin_ran=1; __goblin_now_ms; __goblin_t0=$REPLY
                     __goblin_idle=$(( SECONDS - __goblin_last )); }
__goblin_apply() {
  [[ $__GOBLIN_PLACEMENT == none ]] && return 0
  local rest=$PS1; [[ -n $__goblin_prev ]] && rest=${rest/"$__goblin_prev"/}
  __goblin_prev=${GOBLIN_SEGMENT:+$GOBLIN_SEGMENT }; PS1=$__goblin_prev$rest; }
__goblin_precmd() {
  local ec=$?                                           # FIRST; bash-preexec restores $? per function
  if [[ -z $__goblin_ran ]]; then
    if [[ -z $__goblin_started ]]; then __goblin_started=1
      __goblin_set "$(command goblin prompt --shell=bash --no-cmd </dev/null 2>/dev/null)"
      __goblin_last=$SECONDS; fi
    __goblin_apply; return $ec; fi
  __goblin_now_ms; local ms=$(( REPLY - __goblin_t0 ))
  if (( ec == 127 )); then __goblin_w1=; __goblin_w2=; fi    # Q1
  ( command goblin record --exit=$ec --w1="$__goblin_w1" --w2="$__goblin_w2" --duration=$ms \
      </dev/null >/dev/null 2>&1 & )                    # subshell: no job-control message
  __goblin_set "$(command goblin prompt --shell=bash --exit=$ec --w1="$__goblin_w1" \
      --w2="$__goblin_w2" ${__goblin_rmrf:+--rmrf} --idle-s=$__goblin_idle </dev/null 2>/dev/null)"
  __goblin_ran=; __goblin_last=$SECONDS; __goblin_apply; return $ec
}
preexec_functions+=(__goblin_preexec); precmd_functions+=(__goblin_precmd)
```

- **PROMPT_COMMAND chaining:** we never touch PROMPT_COMMAND. bash-preexec wraps it, keeping the user's existing string or array (array support needs bash-preexec >= 0.5.0 and bash >= 5.1). The hook tests cover both forms.
- **Placement order caveat:** bash-preexec runs `precmd_functions` *before* the user's PROMPT_COMMAND, so a PROMPT_COMMAND that rebuilds PS1 (starship and similar) drops our prefix. Those users set `GOBLIN_PLACEMENT=none` and follow the README recipe.
- `${rest/"$prev"/}` removes our previous prefix **wherever it now sits** (for example after a venv `(env) ` prefix). That keeps "never duplicated" true. `[A-Za-z_]*=*` in `case` is a plain glob, which is bash 3.2 safe.
- The bash here-string uses a temp file on bash < 5.1. That is disk I/O but no subprocess, so it is acceptable.

### 6.3 rm flag scan (same logic in both shells)

For each token after `rm` until a separator token (`;` `&&` `||` `|` `&`) or the end:
- `--`: stop scanning options.
- `--recursive`: set r. `--force`: set f.
- `--*`: ignore.
- `-*`: if it contains `r` or `R`, set r. If it contains `f`, set f.

`rmrf` = r and f. Forms that must be detected: `-rf -fr -Rf -r -f -f -r --recursive --force -rfv -r --force`, plus `sudo rm -rf` and `/bin/rm -rf`. Forms that must not: `rm -r x`, `rm -f x`, `rm -- -rf`, `echo rm -rf`, `rm x; ls -rf`.

## 7. `goblin prompt` (hot path)

```
cfg = state.read_config_cache()               # JSON only; defaults if missing/corrupt
st  = state.load_state()
cmd = None if --no-cmd else mood.Cmd(exit, w1, w2, rmrf)
r   = mood.step(st.mood, st.mood_age, cmd, idle_s, mood.Cfg.from_dict(cfg))
seg = faces.render(r.display, r.badge, shell, color = cfg.color and not os.environ.get("NO_COLOR"))
if cmd is not None and w1 != "goblin" and exit not in SIGNAL_EXITS:
    st.update(mood, mood_age, last_prompt_ts=time.time(), counters += …, last_segment=render_plain(...))
    state.save_state(st)
    if r.changed and cfg.events: from . import events; events.append_event("mood", {"mood": r.mood})
plain = faces.render_plain(r.display, r.badge)
sys.stdout.write(seg + "\n" + plain)            # two lines: GOBLIN_SEGMENT, GOBLIN_SEGMENT_PLAIN
```

Counters: `commands` +1 per real command, `fails` +1 when exit != 0, `commits` +1 when classify -> love from commit words. `pets` +1 in pet/feed.

## 8. `goblin record` (background) and commit detection

```
cfg = config.refresh_cache()                   # M4; until then state.read_config_cache()
if not cfg.events: return
events.append_event("command", {"name": None if exit == 127 else w1[:64], "exit_code": exit, "duration_ms": max(0, ms)})
if w1 == "norminette": append_event("norminette", {"ok": exit == 0, "errors": None})
if gitinfo.is_commit(w1, w2, exit, cfg.commit_aliases):
    info = gitinfo.head_commit(os.getcwd())
    if info: if not cfg.log_commit_messages: info["message"] = None; append_event("commit", info)
events.maybe_trim()
```

- `head_commit` runs `git log -1 --format=%h%x00%s` and `git rev-parse --show-toplevel --abbrev-ref HEAD` with `cwd`, a 2 s timeout each, env `GIT_OPTIONAL_LOCKS=0`, stdin DEVNULL and stdout/stderr captured. Output is decoded as UTF-8 with `errors="replace"`.
- `--amend` is caught by the same path and gets the new hash. Detached HEAD gives `branch="HEAD"`. `git -C`, `git ci` and compound commands are known gaps.
- `record` never writes state.json. The one exception is the fallback design (§11).

## 9. Events writer

- **Path and folders:** `ensure_private_dir(dirname)` creates the folder with 0700. An existing folder is not chmodded; `doctor` warns about loose modes instead.
- **Open:** `fd = os.open(path, O_WRONLY|O_APPEND|O_CREAT, 0o600)`. Then `fstat`: if we own the file and `mode & 0o077`, run `fchmod(fd, 0o600)`. This fixes a file recreated with a loose umask (AC7).
- **Write:** exactly one `os.write(fd, line)` with `len(line) <= 4095`. A short write is ignored (best effort). Then close.
- **Line cap:** `make_line` serialises the line. If it is over the cap and `data.message` is a str, the message is cut by bytes on a UTF-8 boundary to the overshoot plus a margin, then the line is re-serialised. If it is still too big, `None` is returned and the event dropped.
- **Trim** (`maybe_trim`, called only by `record`, `pet`, `feed`, `sleep`, never by `prompt`): `os.stat(path).st_size > TRIM_AT` → open `events.jsonl.lock` (O_CREAT, 0600) → `fcntl.flock(LOCK_EX|LOCK_NB)`. If the lock is busy (BlockingIOError/OSError), skip. Under the lock: re-stat, and continue only if the size is still > TRIM_AT. Read the file, keep the last 2000 lines (the last partial line counts as a line), write them to `tempfile.mkstemp(dir=same folder)` (0600), `os.replace` it over the log, then unlock. The lock file stays in place.
- **Read** (`read_recent`): read the tail (the last 64 KB is enough). Skip malformed lines, lines with `v` > 1, other sources and unknown events.

## 10. Error policy

- `cli.main` wraps the whole dispatch in `try/except BaseException` (including KeyboardInterrupt, SystemExit from argparse and BrokenPipeError). It returns 0. In `prompt`, `record` and `init`, nothing is ever written to stderr. On failure, `prompt` writes nothing to stdout either, so the hook gets an empty segment.
- `GOBLIN_DEBUG=1` prints the traceback to stderr. This is the only exception to silence, for developers and `doctor` (§D).
- For user commands (`status`, `doctor`, `pet`, …): argparse usage errors behave normally (they are not exceptions in our code). Unexpected exceptions are silent and exit 0.
- A corrupt state, a corrupt cache or an unreadable config falls back to defaults. A missing folder is recreated. Permission errors when writing are swallowed. `prompt` still prints the segment if `save_state` fails.
- The shell side: every call has its stderr sent to `/dev/null`; a failed or empty `prompt` empties both segment variables. A missing `goblin` at init gives an empty eval. If `goblin` is removed later, "command not found" goes to the redirected stderr.

## 11. Fallback design (only if the T08 gate fails, p95 >= 50 ms)

- `record` also runs `mood.step` and `save_state`, then writes `<state_dir>/segment.zsh` and `segment.bash` (atomic).
- The hook's precmd replaces the `prompt` call with `GOBLIN_SEGMENT=$(<"$f")` in zsh (no fork) or `IFS= read -r GOBLIN_SEGMENT < "$f"` in bash.
- This brings back a one-prompt lag, which is documented.
- The engine, events and faces are unchanged. Only cli.py (record) and the two hook files change. It is planned as task T08b when needed.

## 12. Acceptance criteria → design → proof

| AC (§12) | Design element | Proving test / action |
|---|---|---|
| 1 install + eval shows goblin (zsh, bash) | pyproject entry point; `cmd_init`; hooks §6; first-prompt `--no-cmd` | `tests/test_acceptance_hooks.py::test_fresh_shell[zsh/bash]` (pip install into a tmp venv, pty with ZDOTDIR/--rcfile); manual `pipx install .` in T21 |
| 2 `false` → sad + `[1]` next prompt; decay; empty Enter no change | `local ec=$?`; `prompt` in precmd (no lag); `step` decay; `ran_cmd` guard | `test_mood.py::test_decay*`, `::test_sad_badge`; `test_acceptance_hooks.py::test_false_true_decay[zsh/bash]`, `::test_empty_enter[...]` |
| 3 norminette fail → panic + event `errors:null` | `classify`; record §8 | `test_mood.py::test_norminette_panic`; `test_record.py::test_norminette_event`; `test_acceptance_events.py::test_norminette_pty` (stub `norminette` exits 1) |
| 4 `git commit` → love + commit event | `classify` love; `gitinfo.head_commit`; record | `test_gitinfo.py` (tmp repo, detached, amend, non-repo); `test_acceptance_events.py::test_commit_love_and_event[zsh/bash]` |
| 5 zsh live sleep, snort once; bash snort; vim time not counted | TMOUT/TRAPALRM §6.1; idle measured prompt→preexec; `step` snort | `test_hook_zsh_idle.py` (idle_minutes=0.05: sleepy appears with no keypress, snort once, `sleep 5` gives no snort); `test_acceptance_hooks.py::test_bash_snort` |
| 6 two shells commit at once → two whole lines | single O_APPEND `write` ≤ 4 KB | `test_events.py::test_parallel_appenders` (2 procs × 500 lines, all parse); NFS best effort in T21 |
| 7 delete state/cache/log → no error, recreated, log 0600 | defaults on missing; `ensure_private_dir`; fchmod | `test_state.py::test_missing_corrupt`; `test_events.py::test_perms`; `test_acceptance_misc.py::test_deleted_files_recreated` |
| 8 `ps` never shows arguments | only w1/w2(git-only)/flags in argv | `test_hook_zsh.py`/`test_hook_bash.py::test_argv_privacy` (stub goblin logs argv; command with secret args); `test_acceptance_misc.py::test_ps_sampling` |
| 9 p95 < 50 ms on 42, or fallback | hot-path import rule §2.1; fast parser; no tempfile | `test_hotpath.py`; `test_timing.py` (`GOBLIN_TIMING=1`) run by owner on 42 (T08) |
| 10 README | README sections | T18 checklist + owner GIF |

## 13. Key decisions and rejected alternatives

| Decision | Rejected alternative | Why |
|---|---|---|
| Hand-written parser for `prompt`, argparse elsewhere | argparse everywhere | argparse + gettext + re cost several ms of the 50 ms budget |
| Plain `__slots__` classes in mood.py | dataclasses / NamedTuple | dataclasses pull in inspect; typing costs import time |
| `DEFAULT_CONFIG` lives in state.py | in config.py | `prompt` needs defaults in M1, before config.py exists, and must not import config.py |
| Shell-side rm/word parsing, tested by running the shell functions | a Python mirror of the parser | two implementations would drift; arguments must not leave the shell anyway |
| `goblin` resolved via PATH on every call | absolute path baked in at init | the SOW requires PATH semantics; it lets tests swap in a stub; hash tables make the lookup cheap |
| Data passed in argv (§4 CLI) | data in env vars (env is private to the user) | the SOW fixes the CLI; w2 is narrowed instead |
| `--shell=` flag on `prompt` | `GOBLIN_HOOK_SHELL` env lookup | an exported env var leaks into nested shells that have no hook |
| `(mtime_ns, size)` cache stamp | mtime only | coarse mtime on NFS |
| idle_minutes may be a float | test-only env override | automates AC5 without adding another knob |

## D. Deviations from the SOW text (approved by owner 2026-12-09; folded into SOW rev. 2.1)

1. `goblin prompt` gets a `--shell={zsh,bash}` flag. It is required so colours are wrapped correctly.
2. w2 is passed only for `git commit` / `git push`. This is stricter privacy than §8 and the same behaviour.
3. `GOBLIN_DEBUG=1` prints tracebacks. Default behaviour stays silent.
4. Commands with `w1 == goblin` are neutral for the mood (§5.4).
5. `GOBLIN_HOOK_SHELL` is exported next to `GOBLIN_HOOK=1`, for `doctor`.
6. state.py lands in milestone 1 (before "state" in M2), because `prompt` must update state.json from the start.
7. `idle_minutes` accepts floats.

## 14. Risks

| # | Risk | Mitigation |
|---|---|---|
| R1 | Python start-up on an NFS venv takes ≥ 50 ms | T08 gate early; §11 fallback ready |
| R2 | bash-preexec quirks (HISTCONTROL=ignorespace, a PROMPT_COMMAND set after our eval, an old user copy < 0.5 without array support) | pin a vendored version; README says "eval last"; test the string and array forms; doctor shows the bash-preexec version |
| R3 | Themes that rewrite RPROMPT/PS1 every prompt (p10k, starship) hide the default placement | `GOBLIN_PLACEMENT=none` + README recipes |
| R4 | A user TMOUT set after our eval gets swallowed by our TRAPALRM | README: eval last; doctor warns when TMOUT != `__GOBLIN_IDLE_S` |
| R5 | flock is unreliable on NFS | trim is best effort; lost lines are accepted by contract |
| R6 | bash < 5 has 1 s duration resolution | documented; contract only says int ms |
| R7 | pexpect tests are flaky on CI | marker-based waits (a user precmd writes `$?` and the segment to a file); generous timeouts; retries are not allowed to hide failures |

## 15. Decisions (owner, 2026-12-09)

- **Q1b** (owner, after round 2 review) w1/w2 are sent only when the shell recognises w1 (zsh `$+commands/aliases/functions/builtins/reswords`, bash `type -t`), checked in preexec; otherwise empty and `name: null`, whatever the exit code. Exit 127 stays as a backstop. Wins over any older text here.
- **Q1** Exit 127: the hook sends empty w1 and w2; the engine treats it as an unknown command (sad); `record` writes `command.name: null`.
- **Q2** `requires-python >= 3.9`; lower it to 3.8 if T02 shows 3.8 on the 42 machines. The code stays 3.8-safe.
- **Q3** Panic and sad win over snort. Snort shows only when the classified mood is ok, happy or love; the wake is consumed either way.
- **Q4** No mood events for display-only sleepy or snort; only persisted changes emit.
- **Q5** Signal exits 130/146/148: no mood change, no decay step, no badge; a `command` event is still written.
- **Q6** Option (b): the hook exports `GOBLIN_SEGMENT_PLAIN` (no wrappers, no colour), used by the starship recipe.
- **Q7** Deviations D1–D7 approved.
