# prompt-goblin: design v1.1 (T22 garden glance, T24 pixel goblin demo)

_Updated after round-11 review (finding N2): A.2, A.3, A.4 and A.6 now match what was built._

Inputs: SOW rev. 2.3 (§4 faces, §5.6, §6), `design.md` (v1, still valid), `00_brief/design-goblin.md`
(sprite and demo spec), owner answers in `tasks.md` T22/T24 (2026-12-11). commit-garden was read, not changed.
Where this file and `design.md` differ, this file wins for v1.1 only.

**Goals.** T22: one prompt after the plant changes, the goblin shows a glance face turned toward the real
widget, with an emotion (grow → beam, wilt → worry). T24: a static, offline browser demo of the pixel
goblin whose mood rules are generated from this repo's Python code.

**Non-goals.** Timer animation frames in the prompt; up/down glances; a garden glyph in the prompt;
the pixel goblin in the real terminal (open question D2); a garden in the demo; any network access.

---

## A. T22 goblin glance

### A.1 Event contract addition (§6, still `v:1`)

New fields in the existing `garden` row are allowed under `v:1`: readers skip unknown fields, and
prompt-goblin is the only reader of `garden`. commit-garden's reader ignores `garden` (`KNOWN_EVENTS =
("commit","mood")` in `sources/events.py`), so its own events cannot loop back.

New §6 row (SOW rev. 2.3, copied into all three SOWs together with T25):

| event | data | Writer |
|---|---|---|
| `garden` | `stage` (int), `health` (0..1), `change` (`"grow"` \| `"wilt"` \| `"replant"`), `x`, `y` (int or null: widget centre on the desktop), `screen` (str or null) | commit-garden (v1.1) |

**Request for commit-garden (owner: paste into that repo as a task):**

> **commit-garden v1.1: write `garden` events for prompt-goblin's glance**
>
> 1. **When.** Append exactly one `garden` event to the shared log when (a) a new commit is counted
>    (`change: "grow"`), (b) the day evaluation raises `wilt` (`"wilt"`), (c) the user replants
>    (`"replant"`). Never on start-up, drag, resize, hide/show, or for a hash already seen.
> 2. **Line.** `{"v":1,"ts":"2026-12-11T10:02:00+01:00","source":"commit-garden","event":"garden","data":{"stage":7,"health":0.75,"change":"grow","x":1712,"y":948,"screen":"DELL U2720Q"}}`
> 3. **Fields.** `stage` = `leaf_count(commits)` (the growth step the plant shows). `health` =
>    `round(1 - wilt, 2)`. `x`, `y` = centre of the widget, `frameGeometry().center()`, in global desktop
>    coordinates: macOS = Qt logical pixels (= points, origin top-left of the main display); X11 = root
>    window pixels (multiply by the screen's `devicePixelRatio` when Qt scaling is on). Both `null` on
>    Wayland (Qt cannot know the position) and while the widget is hidden. `screen` = `QScreen.name()`
>    or `null`.
> 4. **Writing.** Follow §6: path rule, folder 0700 / file 0600, `O_APPEND`, one `write()` under 4 KB.
>    Trimming may be left to prompt-goblin (it trims after every command). On Windows, do not write
>    (the log lives in WSL; appends over `\\wsl$` are not atomic).
> 5. **Tests.** Line format; each trigger writes one event; start-up, drag and duplicate hashes write
>    none; Wayland gives `x`/`y` null; the reader still ignores `garden`.
> 6. **Contract.** Update the `garden` row of §6 in this repo's SOW to the rev. 2.3 text.

### A.2 How the goblin learns its own window position

Runs only in `goblin record` (background, already detached, stdio to `/dev/null`) and in `goblin doctor`
(foreground). Never in `goblin prompt`. New module `src/prompt_goblin/winpos.py` (imports `subprocess`;
not allowed on the hot path).

| Method | Where | Decision |
|---|---|---|
| `CSI 13 t` window-position query | any xterm-like | **Rejected.** The reply arrives on the tty: read from a background job, it races the line editor and lands as typed text; read in `precmd`, it costs a round trip plus a timeout on every terminal that ignores it (GNOME Terminal/VTE, Konsole, kitty; xterm has `allowWindowOps` off by default). Meaningless over ssh/tmux; pixels vs points on Retina. |
| `osascript`, Terminal.app | macOS, `TERM_PROGRAM=Apple_Terminal` | **Used.** Find the window whose tab has `tty` = our tty, return `bounds` (points, same space as Qt on macOS). |
| `osascript`, iTerm2 | macOS, `TERM_PROGRAM=iTerm.app` | **Used.** windows → tabs → sessions, match `tty`, return the window `bounds`. |
| `xdotool` / `xprop` + `xwininfo` | Linux X11 | **Used.** Window id = `$WINDOWID` if set, else the active window (`xdotool getactivewindow`, or `xprop -root _NET_ACTIVE_WINDOW`): `record` starts right after Enter, so the active window is almost always this terminal. Geometry: `xdotool getwindowgeometry --shell ID`, else `xwininfo -id ID` (x11-utils is more common on 42 machines than xdotool; no root needed). |
| none | Wayland, WSL, ssh, tmux/screen, other terminals | **Unknown** → `plant_side` fallback. |

Rules:
- `locate(tty, foreground=True) -> {"x","y","w","h","method"}` or `{"method": null, "reason": "<wayland|wsl|ssh|tmux|terminal|no-consent|denied|error|no-tool>"}`.
  A bad tty (no `ttykey`: not under `/dev/`) → `error`. Unknown `TERM_PROGRAM` on macOS → `terminal`, no osascript.
- Skip conditions, checked first, no subprocess: `SSH_CONNECTION`/`SSH_TTY` → ssh; `TMUX`/`STY` → tmux;
  `WSL_DISTRO_NAME` set → wsl; `WAYLAND_DISPLAY` set or `XDG_SESSION_TYPE=wayland` → wayland (even with
  XWayland's `DISPLAY`, a native terminal is invisible to X tools); no `DISPLAY` on Linux → no-display.
- The tty is passed to osascript as an `on run argv` argument, never pasted into script text.
- Every subprocess: argv list, `stdin=DEVNULL`, output decoded as UTF-8 with `errors="replace"`, timeout 2 s
  (`TIMEOUT`), except foreground osascript on macOS: 60 s (`FOREGROUND_MAC_TIMEOUT`, the Automation dialog
  waits for the user). Output is parsed by pure functions
  (`parse_osascript_bounds`, `parse_xwininfo`, `parse_xdotool_shell`) that tests feed with canned text.
- **macOS Automation consent, once per terminal app.** A background job must never pop up a dialog.
  Consent is stored in `<state_dir>/win/consent.json` (0600, atomic), keyed by `TERM_PROGRAM`:
  `{"Apple_Terminal": "ok", "iTerm.app": "ok"}`. Only a successful foreground osascript (`goblin doctor`)
  sets an entry; a foreground -1743 removes only that app's entry. The background path runs osascript
  only if the current `TERM_PROGRAM` has `"ok"`; otherwise `reason: no-consent` (normal 60 s TTL, so it
  retries once consent exists; doctor tells the user to run `goblin doctor`). Only a real -1743 gives
  `reason: denied`, cached 24 h.
- **Cache:** `<state_dir>/win/tty-<ttykey>.json` (folder 0700, file 0600, atomic), `ttykey` = tty path
  without `/dev/`, `/` → `-` (`ttys003`, `pts-4`). Content: `{"v":1,"ts":…,"x","y","w","h","method","reason"}` (no `consent` field; `ts` = epoch s).
- **When `record` refreshes it:** `garden_glance` is on, `--tty` was given, state.json shows a garden
  event in the last 7 days (`garden_seen_ts`, read only; `record` still never writes state.json), and
  the cache is missing or older than 60 s (`no-consent` included; 24 h for `denied`). Users without commit-garden pay nothing.
- The hook passes the tty: zsh `--tty "$TTY"` (a parameter, no fork); bash runs `tty` once at load
  into `__goblin_tty` (one fork per shell start, none per prompt). Passed to `prompt` and `record`.
  The tty name is already public in `ps`, so this adds nothing to §8.

### A.3 Reading garden events on the hot path

`goblin prompt` must see the event on the first prompt after it lands. A background `record` cannot
deliver it in time (it runs at the same moment as `prompt` for the same command, so the glance would
come two prompts late, and not reliably). So `prompt` reads the log tail itself, cheaply:

- New hot-path module `src/prompt_goblin/glance.py`: imports `os`, `json` only. Imported by
  `cmd_prompt` only on real-command prompts and only when `garden_glance` is true.
- state.json gets `garden_cursor` `[inode, offset]`, `glance` (pending: `{"change","x","y","ts"}` or
  null) and `garden_seen_ts`. All validated in `load_state` like the existing keys (`glance` with the
  same `change`/`ts` checks as below). `garden_seen_ts` is a float epoch: `time.time()` when `prompt`
  took a garden event, not the event's ISO `ts`; `winpos` accepts only a finite positive int/float.
- `read_garden(path, cursor, seen_ts=None) -> (latest_or_None, new_cursor)`: one `os.stat`; same inode
  and size → return at once (no open). Else read from `offset` (at most the last 8 KB; if that window
  starts after the cursor, one extra byte decides whether the first line is whole), consume complete
  lines only, `json.loads` only lines containing `"garden"`, keep the newest valid one (`source ==
  "commit-garden"`, `v <= 1`, `change` in `grow|wilt|replant` else the event is ignored, `ts` kept only
  if a str of at most 40 printable-ASCII chars else `""`; bad `x`/`y` become null).
- No cursor yet → cursor jumps to the end, nothing replayed. Inode changed or size < offset (trim):
  with a positive `seen_ts` (`prompt` passes `garden_seen_ts`) the new file is re-read from its start (last 8 KB)
  and events whose ISO `ts` is <= `seen_ts`, unparsable, or more than 24 h older than the file's mtime are dropped; without `seen_ts`, or with `0.0`
  (no history), the cursor jumps to the end.
- A newer garden event replaces a pending one. Cost: one stat plus a read of about 200 bytes
  (the goblin's own `command` lines). `tests/test_hotpath.py` and the T08 timing gate cover it.

### A.4 Direction rule and fallback

`side_for(win, gx, gy, plant_side, now=None) -> "left" | "right"` (pure, in `glance.py`):
- With `now` (epoch s; `prompt` passes `time.time()`), the cached window is used only if its `ts` is
  present and `-300 s <= now - ts <= 24 h` (missing, stale or future → ignored); else `plant_side`. Without
  `now` the age check is skipped (tests only).
- `win` = the cached window of this tty and `gx`, `gy` from the pending
  event both known: `dx = gx - (win.x + win.w / 2)`; `dx > 0` → right, `dx < 0` → left.
- Otherwise (no tty, no cache, method null, `x`/`y` null, `dx == 0`) → `plant_side`.
- Up/down are not used: they have no readable text face, and a widget straight above or below the
  terminal is rare. Same coordinate space on both sides (A.1 item 3, A.2 table).
- Config (flat keys, `config.py` validation, copied into `config.cache.json`):
  `plant_side = "right"` (`left` | `right`; invalid → right), `garden_glance = true`.

### A.5 Faces, emotions and precedence

New `faces.FACES` entries (display keys only, not moods; never persisted, no `mood` event). The face
inside the brackets moves one cell toward the plant; all are 8 characters wide, ASCII only.

| change | key (right / left) | right | left | colour |
|---|---|---|---|---|
| `grow` | `glance_happy_right` / `_left` | `( ^ v ^)` | `(^ v ^ )` | 92 |
| `wilt` | `glance_worry_right` / `_left` | `( o ~ o)` | `(o ~ o )` | 33 |
| `replant`, unknown | `glance_ok_right` / `_left` | `( o . o)` | `(o . o )` | 32 |

Display precedence on a real-command prompt (Q3 extended): **panic > sad > snort > glance > love > happy > ok**.
Pure helper in `mood.py`, applied after `step` (step itself is unchanged):

```python
GLANCE_OVER = ("ok", "happy", "love")
def glance_display(display: str, change: "Optional[str]", side: str) -> "Tuple[str, bool]":
    """(new display, consumed). Shows the glance only over ok/happy/love; otherwise keeps it pending."""
```

- **Lasts one prompt.** The first real-command prompt whose display is ok/happy/love shows the glance
  and clears it. Snort, sad and panic postpone it (a night's wilt shows after the morning snort).
- Not consumed by: empty Enter, `--no-cmd` renders (first prompt, live sleep), `goblin …` commands,
  signal exits. Mood, age and decay are untouched; the badge still shows.
- One goblin: the pending glance is global, so the first shell to draw a real prompt shows it,
  using its own window position.
- Typical flow: `git commit` → love; commit-garden writes `grow`; next command → `( ^ v ^)` toward
  the plant; the prompt after that → love again until decay.

### A.6 `goblin doctor`

Three new lines, same `ok|warn|fail  <check>  <detail>` format. Doctor runs `locate` live for its own tty
(`os.ttyname(0)`) with `foreground=True` (macOS timeout 60 s), writes the cache and, on success, the
consent entry for this `TERM_PROGRAM` in `win/consent.json`; it never fails the run.

```
ok    garden     last garden event 2026-12-11T10:02:00+01:00 (grow, at 1712,948)
warn  garden     no garden events in the last part of the log (commit-garden v1.1 not running?)  |  ok  garden  glance off (garden_glance = false)
ok    window     osascript Terminal.app: x=120 y=80 w=900 h=600
warn  window     unknown (wayland): using plant_side = right
warn  window     no consent for this terminal app yet: run `goblin doctor` in a foreground terminal
ok    direction  right (plant is 1140 px to the right of this window)
```

### A.7 Privacy

No new data leaves the machine and nothing is sent over a network. Window coordinates stay in the
state folder (0700/0600). Widget coordinates sit in the shared log, which is already 0600. osascript,
xdotool and xwininfo are local IPC. New argv content is the tty path only (already shown by `ps`).
`garden_glance = false` turns off both the log tail read and the window lookups.

### A.8 Tests

- `test_glance_faces.py`: six glance keys exist, 8 chars, ASCII, valid colours; `glance_display`
  table: ok/happy/love → shown and consumed; snort/sad/panic/sleepy → not shown, kept; no pending → unchanged.
- `test_glance.py`: `read_garden` with no change (no open: monkeypatched `open` raises), partial last
  line, trim (smaller size, new inode), first run jumps to end, foreign source, `v:2`, bad fields,
  newest wins; `side_for` table incl. fallbacks and a stale cache; config keys valid/invalid; state
  round-trip of the new keys; old state.json files without them still load.
- `test_winpos.py`: skip conditions per env; canned osascript/xwininfo/xdotool outputs; -1743 → denied
  and cached for 24 h; no consent → osascript not run in the background; refresh TTL; stub binaries on
  `PATH`, the tty reaches osascript only as an argument.
- `test_r11_glance_e2e.py` (pty, zsh and bash): append a `garden` line by hand → the next real prompt
  shows the glance once, the one after shows the mood again; empty Enter does not consume it; `false`
  postpones it; stub `osascript`/`xwininfo` on PATH steer left vs right; `garden_glance = false` → never.
- `test_hotpath.py`: `.glance` allowed; `subprocess` and `.winpos` still forbidden.

---

## B. T24 pixel goblin web demo

### B.1 Demo repo (separate, created by the owner: proposed name `prompt-goblin-demo`)

```
prompt-goblin-demo/
  index.html          markup only; CSP meta: default-src 'self'; connect-src 'none'; no inline script
  style.css           palette and layout from design-goblin.md; @font-face for fonts/
  goblin-moods.js     GENERATED here by _tools/export_moods.py, copied in unchanged
  engine.js           port of mood.step / classify / badge_for (about 40 lines), reads GOBLIN_MOODS
  sprites.js          16x16 rect tables per sprite (design-goblin.md + snort)
  goblin.js           renders the sprite as inline SVG (crispEdges), aria-label "goblin: <mood>"
  shell.js            fake shell: input, history, commands, prompt, idle timer, GIF mode
  fonts/              JetBrains Mono, Pixelify Sans, Nunito: latin-subset woff2 + OFL.txt (all OFL)
  tests/engine.test.mjs   node --test: engine.js reproduces every case in goblin-moods.js
  README.md, LICENSE (MIT)
```

- Plain `<script>` tags (no modules, no `fetch`), so it also works from `file://`. No build step, no
  package.json, no runtime network (the CSP enforces it). Font stacks fall back to
  `ui-monospace, Menlo, Consolas, monospace` and `system-ui, sans-serif`; `font-display: swap`.
- itch.io: upload a zip of the repo root without `tests/` (`index.html` at the zip root), as
  "HTML, played in browser". The README gives the one-line `zip` command.

### B.2 `_tools/export_moods.py` and the agreement test (this repo)

`python3 -I _tools/export_moods.py [--out PATH]`, default `02_build/output/goblin-moods.js` (committed).
It adds `src/` to `sys.path` and imports `faces`, `mood` and `state.DEFAULT_CONFIG`. The output is
deterministic (sorted keys, no timestamp, no commit hash) and has two lines:

```
// generated by prompt-goblin _tools/export_moods.py. Do not edit; re-export and copy.
window.GOBLIN_MOODS = {"schema":1, ...};
```

```json
{"schema":1,
 "moods":["ok","happy","love","sad","panic","sleepy","snort"],
 "precedence":["panic","sad","love","happy","ok"],
 "signal_exits":[130,146,148],
 "faces":{"ok":{"face":"(o . o)","color":"32"}, "...":"every FACES entry, glance keys included"},
 "defaults":{"idle_minutes":10,"mood_decay_prompts":3,"happy_commands":["..."],"commit_aliases":["gc","gcm"],"show_exit_badge":true},
 "cases":[{"prev":["ok",0],"cmd":{"exit_code":2,"w1":"make","w2":"","rmrf":false},"idle_s":0,
           "expect":{"mood":"sad","mood_age":0,"display":"sad","badge":2,"changed":true}},
          {"prev":["sad",0],"cmd":null,"idle_s":700,"expect":{"...":"..."}}]}
```

- `cases` = `mood.step` run over a fixed grid: every previous mood × age 0..3 × the commands
  {`true`, `false`, exit 127 with empty w1, 130, 146, 148, 139, `make` 0/2, `norminette` 0/1,
  `git commit` 0/1, `git push`, `gc`, `rm -rf`, `goblin`} × idle 0 / over the threshold, plus `cmd:null`
  (no command). Expected values come from Python and are never hand-written. Rejected: a declarative
  rule language in JSON, which would mean more code than the port and a second place for rules to drift.
- `tests/test_export_moods.py`: (1) a fresh export equals the committed `02_build/output/goblin-moods.js`
  byte for byte, so changing `faces.py`/`mood.py` without re-exporting fails CI, and the message says
  "re-export and copy into the demo"; (2) the grid reaches every `classify` branch and every display
  value; (3) two runs are identical. Demo side: `node --test tests/` runs `engine.js` on every case.

### B.3 Sprites

From `design-goblin.md`, as data in `sprites.js`: fixed parts plus eyes/mouth for ok, happy, love, sad,
panic, sleepy. Panic "white" = `#ffffff`. New **snort** sprite in the same style (fill `#1b1424`
unless noted):

| Part | Rects | Colour |
|---|---|---|
| small eye (left) | (6,7,1,1) | `#1b1424` |
| big eye (right) | white (9,5,3,3), pupil (10,6,1,1) | `#ffffff`, `#1b1424` |
| mouth | (7,10,2,1) | `#1b1424` |
| snort puffs | (13,9,1,1) (14,8,1,1) | `--mute #b9a9c6` |

Glance faces have no sprite (the demo has no garden). Any `faces` key without a sprite falls back to
the `ok` sprite, and the face text in the prompt still comes from the export.

### B.4 Behaviour: reproduced vs simplified

Reproduced through `engine.js`, the same rules as the CLI: precedence, decay (3 prompts), badge `[n]`
only when non-zero and not a signal exit, snort once after waking (but sad/panic win), own commands
neutral, empty Enter changes nothing, Ctrl-C = exit 130 (no change). `pet`/`goblin pet` and
`feed`/`goblin feed` → love, `sleep`/`goblin sleep` → sleepy (as `mood.force`). Where design-goblin.md
says `feed` → happy, the CLI rule (love) wins, per owner answer 2.

| Command | exit, w1/w2 | Output |
|---|---|---|
| `help`, `ls`, `whoami`, `cat goblin_snacks.txt`, `clear`, `true` | 0 | fixed text |
| `false` | 1 | none |
| `make` | 2, w1 `make` | `make: *** [all] Error 2` |
| `norminette` | 1, w1 `norminette` | two fake norm errors |
| `rm -rf …` (rmrf parsed in JS, same forms as §6.3) | 1, rmrf | "the goblin grabs your wrist" |
| `git commit -m "…"` / `git push` | 0, git + commit/push | fake one-line git output |
| `exit` | 0 | "nice try." |
| anything else | 127, w1 empty | `goblin: command not found: <word>` |

Simplified: idle = **20 s** of no input at the prompt (`cfg.idle_s = 20`, not `idle_minutes`), which
shows sleepy live like zsh; the next command passes `idle_s ≥ 20` to the engine, prints
`*goblin wakes up with a snort*` and shows snort. State lives in page memory only (no storage). No
event log, no garden, no colours from config. Prompt: `goblin@shell [code] (face) $`, the line in
`--lime`, `[code]` in `--warn`, the face coloured by a fixed ANSI → palette map (32 `--moss`,
92 `--lime`, 95 `#ff8fc7`, 34 `#7fd4ff`, 91 `--warn`, 36 `--mute`, 33 `--ember`).

### B.5 Keyboard, reduced motion, mobile

- A real `<input>` with a label, focused on load; Enter runs, Up/Down walks history, Ctrl-C clears
  (130), Tab is never trapped. Quick buttons (make, norminette, pet, rm -rf /) are `<button>`s with a
  visible focus ring. Output region has `role="log"` `aria-live="polite"`. The sprite is `role="img"`
  with a mood label.
- `prefers-reduced-motion: reduce`: no panic shake, no transitions, and GIF mode types instantly.
- ≤480 px: goblin panel on top, 110 px high; no horizontal scroll at 320 px; input font-size 16 px
  (no iOS zoom); buttons at least 44x44 px; `autocapitalize="off" autocorrect="off" spellcheck="false"`.

### B.6 README GIF (`docs/goblin.gif` in this repo, T18)

`index.html#gif` plays a fixed script: `make` (sad [2]) → `true` ×3 (decay to ok) → `norminette`
(panic) → `git commit -m "fix"` (love) → `sleep` → `ls` (snort). Typing at 12 chars/s, 1.2 s pause
per prompt, quick buttons hidden, about 20 s in total. The owner records the card region (macOS:
QuickTime screen recording) and converts it:
`ffmpeg -i in.mov -vf "fps=12,scale=640:-1:flags=neighbor,split[a][b];[a]palettegen[p];[b][p]paletteuse" docs/goblin.gif`
(the target is under 2 MB; `neighbor` keeps the pixels crisp).

---

## C. Tasks

See `tasks.md`, "Milestone 5 (v1.1)": T22a–T22g and T24a–T24g, rounds 11–14.

## D. Key decisions

| Decision | Rejected | Why |
|---|---|---|
| `prompt` tails the log from a cursor | `record` writes a pending-glance file | `record` runs alongside `prompt`, so the glance would come two prompts late, at random |
| Window lookup in background `record`, cached per tty for 60 s | lookup in `prompt`; `CSI 13 t` | 50 ms budget; tty races (A.2) |
| osascript in the background only after one foreground `doctor` | always | a surprise macOS consent dialog from a background job |
| Left/right only, shifted text face | up/down faces; timer frames | owner answer (one face); unreadable in text |
| Glance shown over ok/happy/love, postponed by snort/sad/panic | dropped when blocked | otherwise overnight wilt is never seen after the morning snort |
| Export golden cases + JS port | rules as JSON data | less code, a single source of truth, the agreement is tested |
| `goblin-moods.js` (one JS assignment) | `moods.json` + `fetch` | `fetch` fails on `file://`; CSP `connect-src 'none'` |

## E. Risks and open questions

Risks: macOS may still ask for Automation consent the first time `doctor` runs (T22g checks this on
the owner's Mac). On HiDPI X11 with Qt scaling, a wrong coordinate scale only flips the side near the
centre. On NFS the extra stat+read in `prompt` is measured by T08 when it runs.

Open questions for the owner (real decisions only):
1. **D1** Approve the §6 `garden` row change (A.1) as SOW rev. 2.3, copied into all three SOWs with T25.
2. **D2** T24 Q4: keep the real terminal text-only (recommended; a half-block pixel goblin in
   `goblin status` is out of scope), or add it later as a new task?
3. **D3** Demo repo name `prompt-goblin-demo`, created by you, or by Claude with your OK?

## F. Owner decisions (2026-12-11)

- **Design approved**, with the task split into rounds 11-14. Building starts after PR #9 is merged.
- **D1 approved:** the §6 `garden` row change (A.1) becomes SOW rev. 2.3; it is copied into the commit-garden and campfire SOWs together with T25.
- **D2: add a pixel goblin to the real terminal later**, as a new task (T26) after T22/T24. T24 stays web-only.
- **D3: Claude creates the demo repo** `selezenart/prompt-goblin-demo` (private) and the folder `~/Documents/prompt-goblin-demo` when T24 starts.
