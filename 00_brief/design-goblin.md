# Design reference: the goblin (from "Small Useless Friends")

Source: the owner's design page "Small Useless Friends" (claude.ai artifact, made 2026-12-09 in the chat
that also produced the three SOWs). Only the goblin nook is copied here; the page also has the commit
garden and the campfire. Screenshot: `00_brief/design-reference.png`. This file is the spec for T22 and T24.

## Look

- Card: dark nook `#251b31` with a 2 px border `#3a2c4a`, radius 18 px. Inside, the toy is a grid of
  two columns: the goblin panel (110 px wide, background `#1a1322`, 12 px padding) and the terminal
  (background `#120d18`). On phones (≤480 px) the goblin sits on top, 110 px high.
- Page palette: `--bg #1b1424`, `--nook #251b31`, `--line #3a2c4a`, `--ink #f3e9dc`, `--mute #b9a9c6`,
  `--moss #7cc46b`, `--ember #ff8a3d`, `--lime #c6f04a`, `--warn #ff5d73`.
- Fonts: terminal "JetBrains Mono" 14 px / 1.5; headings "Pixelify Sans"; body "Nunito".
- Terminal text: output `#cfc3dc`, errors `--warn`, echoed commands `--lime`.
- Prompt: `goblin@shell [code] (face) $` in `--lime`; the `[code]` part (only when non-zero) in `--warn`.
- First line: `welcome. type "help". the goblin is listening.`
- Motion: panic shakes the sprite (`translateX(.4px)` every .15 s); all motion off with
  `prefers-reduced-motion`.

## Sprite (SVG, viewBox 0 0 16 16, `shape-rendering="crispEdges"`)

Fixed parts:

| Part | Rects (x, y, w, h) | Colour |
|---|---|---|
| Ears | (0,5,3,2) (13,5,3,2) (1,4,2,1) (13,4,2,1) | `#8fd14f` |
| Head | (3,3,10,10) | `#a6e25b` |
| Chin line | (3,12,10,1) | `#6aa33a` |
| Top band | (4,3,8,1) | `#c6f04a` |
| Body | (4,13,8,3) | `#5b3f7a` |

Eyes and mouth (fill `#1b1424` unless noted):

| Mood | Face text | Eyes | Mouth |
|---|---|---|---|
| ok | `(o . o)` | (5,6,2,2) (9,6,2,2) | (7,10,2,1) |
| happy | `(^ v ^)` | (5,7,2,1) (9,7,2,1) | (6,10,4,1) (5,9,1,1) (10,9,1,1) |
| sad | `(; _ ;)` | (5,7,2,1) (9,7,2,1), tear (5,8,1,2) `#7fd4ff` | (6,10,4,1) (5,11,1,1) (10,11,1,1) |
| panic | `(O _ O)!` | white (4,5,3,3) (9,5,3,3), pupils (5,6,1,1) (10,6,1,1) | (6,10,4,2) |
| sleepy | `(- . -) z` | (5,7,2,1) (9,7,2,1) | (7,10,2,1); a "z" at (12,3), size 3, `--mute` |
| love | `(^ 3 ^)~` | hearts (4,5,1,1) (6,5,1,1) (4,6,3,1) (5,7,1,1) (9,5,1,1) (11,5,1,1) (9,6,3,1) (10,7,1,1) `#ff5d73` | (7,10,2,1) (6,9,1,1) (9,9,1,1) |

The CLI also has `snort` `(o . O)*snort*`, which the design has no sprite for: T24 must add one
(e.g. one big eye, one small) in the same style.

## Behaviour in the demo

- Moods per command: success → happy; `make` fails → sad, code 2; `norminette` errors → panic, code 1;
  unknown command → sad, code 127; `pet` → love; `feed` → happy; `sleep` → sleepy; `rm -rf ...` → panic
  ("the goblin grabs your wrist"); `git commit -m "..."` → love, and the garden grows.
- Idle: falls asleep after 20 s (demo time); the next key wakes it with `*goblin wakes up with a snort*`.
- Commands: `help`, `ls`, `cat goblin_snacks.txt`, `make`, `norminette`, `pet`, `feed`, `sleep`, `whoami`,
  `git commit -m "msg"`, `clear`, `exit` ("nice try."). Quick buttons: make, norminette, pet, rm -rf /.
- Goblin ↔ garden link in the design: a commit typed in the goblin's terminal makes the garden plant
  grow a leaf and sway for 350 ms. This is the visual idea behind T22.

## Differences from the real CLI (to settle in T24)

- The demo's mood rules are simpler than `mood.py` (no decay counts, no snort precedence, demo idle 20 s
  instead of `idle_minutes`). The demo should reuse the real rules (T24 open question 2).
- The demo's terminal prompt is lime for the whole line; the CLI colours each face per mood (`faces.py`).
