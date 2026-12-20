# prompt-goblin: design T26 (pixel goblin in the real terminal)

Inputs: owner decision D2 (`design-v1.1.md` §F), `00_brief/design-goblin.md`, the demo repo's `sprites.js`
(newer than the brief's tables: it has snort and a "z" above the head), `design.md` §2.1 (hot path).
Claims marked "checked" were tried with throw-away scripts on macOS with Python 3.9 and 3.14.

**Goal.** `goblin status`, run by hand in a colour terminal, shows the 16x16 goblin for the current mood.

**Non-goals.** Anything in the prompt segment or in `goblin prompt`; a `goblin watch` command (owner said
no); glance sprites; a config switch; asking the terminal for its colours; animation (question Q2).

---

## 1. What `goblin status` prints

There are three forms. The data lines are the same in all of them.

**A. Sprite**: stdout is a terminal, colours are on, UTF-8, and wide enough. The goblin stands beside
the two short lines; events and paths stay full width below.

```
                
                
                
     ▄▄  ▄▄       mood      happy (age 1)
     ▄    ▄       counters  commands=128 fails=9 commits=14 pets=3
      ▄▄▄▄      
                
                
last events (1):
  2026-12-20T10:02:00+01:00  command  {"name":"make","exit_code":0,"duration_ms":812}
events    <data dir>/useless-friends/events.jsonl
config    <config dir>/prompt-goblin/config.toml
state     <state dir>/prompt-goblin/state.json
```

(Without colour the mock-up loses the filled cells: head, ears and body are spaces with a background.)

**B. Text face**: stdout is a terminal, but one of the conditions for A is missing.

```
mood      happy (age 1)  (^ v ^)
counters  commands=128 fails=9 commits=14 pets=3
```

**C. Plain**: stdout is a pipe or a file. Byte for byte what it prints today: no face, no escape codes.

- The sprite is always 8 rows of 16 cells, then a gap of 2. The text sits on rows 4 and 5. The top row is
  empty for every mood except sleepy ("z") and serves as a margin. At most 17 lines in total.
- **Why not all lines beside it:** event lines carry up to 300 characters of JSON. They would wrap through
  the goblin or have to be cut, and status shows them uncut today.

**Mood shown.** The sprite key is `st["mood"]`, the same value as in the `mood` line, so they cannot
disagree. Status does not show the garden glance, the one-prompt snort or live sleep today, and that stays
so: none of them is stored as a mood (`state._MOODS`). The sleepy sprite therefore appears only after
`goblin sleep`, and the snort sprite never does. The prompt after `goblin status` also shows the
stored mood (`mood.step` leaves it alone for `goblin` commands).

## 2. Sprite data and keeping it in step

New module `src/prompt_goblin/sprites.py`, imported only inside `cmd_status`:

```python
FIXED = ((0, 5, 3, 2, "#8fd14f"), ...)          # x, y, w, h, colour: same rects as sprites.js
FACES = {"ok": (...), "happy": (...), ...}      # the same seven keys, snort included
XTERM = {"#8fd14f": 113, ...}                   # 256-colour index per colour (section 4)

def color_level(env) -> int                     # 0 none, 256, 24 (bit)
def rows(mood: str, level: int) -> list         # 8 strings, 16 cells each, every row ends reset; unknown mood -> ok
def beside(mood: str, head: list, out, env) -> "Optional[list]"
    # the 8 rows with `head` at rows 4-5; None if level 0, not encodable, or too narrow
```

- **Source of truth: the demo's `sprites.js`.** An unchanged copy is committed as `tests/data/sprites.js`.
  `tests/test_sprites.py` reads the rects out of that copy (a few regexes and `json.loads`; checked, no
  Node needed) and requires them to equal `FIXED`/`FACES`. It never looks at the sibling checkout.
- **When a sprite changes:** edit the demo, copy the file here, and the test fails until `sprites.py`
  matches. If the outline or chin changed, check `TERMINAL` too (section 4): it is drawn over the
  shared rects. To compare the copies by hand: `cmp tests/data/sprites.js ../prompt-goblin-demo/sprites.js`.
- **Limit:** if someone changes the demo and copies nothing, no test notices. `goblin-moods.js` has the
  same limit in the other direction. The result is only a slightly different goblin.

## 3. Conditions for the sprite

Checked in this order; the first miss gives the text face (the first row gives plain output):

| Check | Rule |
|---|---|
| stdout | `sys.stdout.isatty()`; if not → form C |
| config | `color = false` → text face. Read with `config.load_config()`: it writes nothing (status must stay read-only) and a change counts at once |
| `NO_COLOR` | set and not empty → text face (same rule as the prompt) |
| `TERM` | unset, empty or `dumb` → text face, even with `COLORTERM` |
| 24-bit | `COLORTERM` is `truecolor` or `24bit` |
| 256 | else `TERM` contains `256color` |
| neither | text face (16-colour terminals, Linux console) |
| encoding | `▄` must encode in `sys.stdout.encoding` |
| width | 18 + the longest of the two text lines ≤ `os.get_terminal_size(stdout).columns`; 0 or an error → text face |

- **tmux:** no special case. By its documentation it converts 24-bit colours itself when the outer
  terminal lacks them (not tested here). **GNU screen** (`TERM` starts with `screen`, no `TMUX`):
  `COLORTERM` is ignored, because it is inherited from the outer terminal and screen 4 has no 24-bit.
- **ssh** usually drops `COLORTERM`, so 256 colours is the normal case there. A terminal with its own
  `TERM` name and no `COLORTERM` (for example `xterm-kitty` over ssh) gets the text face.
- **Width in practice:** the example above needs 66 columns (checked: 66 fits, 65 does not). Six-digit
  command counters still fit in 80. `COLUMNS` is not consulted.
- **Locale:** with `LC_ALL=en_US.ISO8859-1` or US-ASCII the check fails → text face (checked). With
  `LANG=C` or no locale, Python 3.9+ itself switches to UTF-8, so the sprite is drawn. That is right for
  current terminals; a true non-UTF-8 terminal with `LANG=C` would show garbage, and `NO_COLOR=1` fixes it.
- **No new config key.** `color = false`, `NO_COLOR` or a pipe already turn it off.

## 4. Colours and transparent pixels

Two pixels, top and bottom, make one cell:

| top / bottom | cell |
|---|---|
| both empty | space, default colours |
| only top | `▄` in reverse video (`ESC[0;7;…m`) with foreground = top: the cell fills with top, the lower half takes the terminal's background |
| only bottom | `▄` with foreground = bottom, default background |
| same colour | space with that background (no font involved, so no gaps) |
| two colours | `▄` with foreground = bottom, background = top |

`▀` is never used (changed 2026-12-20 after the owner's look in a real terminal): with line spacing above
1.0 it starts below the top of its cell, and the background showed as dark lines over the ears, eyes, mouth
and chin. A cell background has no such gap, so the top pixel is always the background.

Second and third look, same day: in the owner's terminal `▄` ends 1 of 28 screen pixels above the bottom of
its cell, so every half-block cell shows a thin line of its background there. The terminal sprite therefore
differs from `sprites.js` (`TERMINAL` in `sprites.py`; approved by the owner), so that the outline and the
chin need no half blocks:

- head one pixel taller: y 2 is filled like y 3 (the bright strip is two pixels thick)
- ear tips start and ears end one pixel lower: x 0 and 15 empty at y 5; x 0-2 and 13-15 filled at y 7
- chin corners empty (x 3 and 12, y 12); chin shadow two pixels thick (x 4-11, y 13)

Half blocks remain in the face (a 1-pixel line can show under a mouth) and in the "z" of sleepy.

A colour change writes one `ESC[0;…m`; every row ends with `ESC[0m`. No other escape codes are used, and
no background runs to the end of a line. One sprite is under 1 KB.

Empty pixels keep the terminal's own background, so there is no box and no light/dark detection. I drew
all seven sprites on white, black, dark grey and cream (checked as images). The near-black ink and the
white eyes only occur inside the head, never against the background. The weakest spots are the lilac "z"
on white (contrast 2.2) and the purple body on black (2.4). Both are readable; neither carries information
that the `mood` line does not.

256 colours, as a fixed table. Colours 0-15 are avoided because themes change them:

| Part | Hex | Index | Part | Hex | Index |
|---|---|---|---|---|---|
| ears | `#8fd14f` | 113 | eyes, mouth | `#1b1424` | 234 |
| head | `#a6e25b` | 149 | white | `#ffffff` | 231 |
| chin | `#6aa33a` | 71 | tear | `#7fd4ff` | 117 |
| top band | `#c6f04a` | 191 | heart eyes | `#ff5d73` | 203 |
| body | `#5b3f7a` | **54** | "z", puffs | `#b9a9c6` | 146 |

All are the nearest entry of the 256-colour cube and grey ramp, except the body: the nearest (60) looks
slate grey, 54 stays purple.

## 5. Wiring and failure behaviour

In `cli.py`, `cmd_status` builds `head` (the `mood` and `counters` lines) and `rest` as today, then:

```python
def _status_head(mood_name: str, head: list) -> list:
    """On a terminal: the sprite beside `head`, else the text face. Any error: `head` unchanged."""
```

- Not a terminal → returns `head`; `sprites` and `config.load_config` are not touched.
- Any exception → `_debug()` and `head` unchanged. The sprite can never cost the user the status text.
- Everything is written in one `write`, exit code 0, as today.
- **Bug found, fixed in the same task:** in a non-UTF-8 locale, one event with a character outside it
  (say an emoji in a commit message) makes `goblin status` print nothing at all: the
  `UnicodeEncodeError` is swallowed (checked with `LC_ALL=en_US.ISO8859-1`). Fix: on that error only, write
  the text again with unknown characters as `?`. Without it the promised text fallback would be empty.

**Hot path.** `goblin prompt` never reaches this code. `cli.py` gains no top-level import, and
`test_hotpath.py` gets `prompt_goblin.sprites` in `FORBIDDEN`.

## 6. Tests and README

- Existing status tests should pass unchanged: they use a pipe, or `TERM=dumb` in `shellpty.py`, where
  `^mood\s+\S+` also matches the line with the face.
- New `tests/test_sprites.py`: equality with the copy; each sprite is 8 rows of 16 cells once escape codes
  are removed; every row ends reset; only `38/48;5` at level 256 and `38/48;2` at 24; every colour is in
  `XTERM`; a table of `color_level` cases from section 3.
- New `tests/test_status_pixels.py`, the real CLI in a pty with given `TERM`, `COLORTERM`, locale and size:
  forms A and B for every row of section 3; form C compared with a fixed expected text; `color = false`;
  broken sprite data gives the plain text; nothing is created on disk; the locale bug.
  Skips without `pexpect`, or if the Latin-1 locale is not installed.
- README: the `goblin status` row becomes "the pixel goblin, mood, last events, file paths", plus two
  sentences on when it turns into the text face. No new picture: `docs/goblin.gif` stays.

## 7. Key decisions

| Decision | Rejected | Why |
|---|---|---|
| Goblin beside the two short lines | above everything; all lines beside it | above adds 2 lines and leaves the right side empty; event lines are too long |
| Too narrow → text face | a second, stacked layout | one layout to test; 80 columns is enough |
| Piped output unchanged | the text face there too | scripts may read it |
| Rects copied into Python, checked against a committed copy | generating `sprites.js` from Python; reading the sibling repo in tests | the demo's file is finished and hand-written; CI has no sibling checkout |
| `COLORTERM`/`TERM` rules | `curses`/terminfo; asking the terminal | `curses` may be missing from a Python build; asking means raw mode and a timeout |
| Fixed 256-colour table | nearest colour computed at run time | less code, and the body needs a hand-picked value |

## 8. Risks

- Seen in one real terminal only (the owner's, T26b). Another font or line spacing can still show thin
  lines, mainly in the face.
- Not tested: tmux (not installed here) and GNU screen.
- Making the window narrower afterwards wraps the printed goblin, like any other text.
- Screen readers may read the block characters aloud; `NO_COLOR=1` or `color = false` gives the text face.

## Owner decisions

Approved by the owner 2026-12-20 as recommended: Q1 goblin beside the text, Q2 no animation for now.

- **Q1 Layout:** goblin beside `mood` and `counters`, events and paths below (section 1).
  *Recommended: yes.* The alternative is the goblin above all lines: 2 lines longer, but it then needs only
  16 columns instead of about 66.
- **Q2 Animation:** should the goblin move in the terminal? *Recommended: no, ship the still goblin first.*
  If you want movement after seeing it, add it as a separate task: `goblin status --animate`, which plays a
  few seconds, then leaves the still picture. What it costs:
  - New art. The demo's only motion is the panic shake, and it moves 0.4 pixel, which a terminal cannot do.
    Blinking or breathing needs new frames, drawn in the demo first so the two stay in step.
  - Status would hold the prompt for those seconds. It must hide and restore the cursor, also after Ctrl-C,
    keep typed keys from breaking the picture, and handle a resized window.
  - More code and pty tests than the still goblin itself, most of it for that clean-up.

  Not recommended: playing it on every `goblin status`, because that makes a quick command slow.
