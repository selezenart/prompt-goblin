# prompt-goblin: design T27 (`goblin status --animate`)

Inputs: owner's choice 2026-12-20 (a new option, plays until Ctrl-C), `design-t26.md` (section 4: half blocks),
`sprites.py`, `cli.py`. Claims marked "checked" were tried with a throw-away prototype in a pty (macOS,
Python 3.14, zsh and bash).

**Goal.** `goblin status --animate` plays the goblin with small moves beside the `mood` and `counters` lines
until Ctrl-C, then leaves what `goblin status` prints.

**Non-goals.** Any change to plain or piped `goblin status`; animation in the prompt; new art; a config key or
a speed option; live events list; changes to the web demo.

**To know first:** the web demo has only one motion, the panic shake. It does not blink. Blinks, hops, tears
and the "z" below are new here, but built only from rects that already exist.

## 1. Frames

One tick is 0.2 s. A mood is a short loop of (ticks, face, rows up, cells right):

| Mood | Loop | Built from |
|---|---|---|
| ok | eyes open 2.8 s, closed 0.2 s | closed = sleepy face without "z" |
| happy, love | stand 1.4 s, hop 0.2 s | still face, one row up |
| sad | tear 2.0 s, no tear 0.8 s | sad face without the tear rect |
| panic | left 0.2 s, right 0.2 s | still face, one cell right |
| sleepy | "z" 1.6 s, no "z" 1.0 s | sleepy face with and without "z" |

- **Moves are whole cells only.** A hop is one row = 2 pixels: the finished rows move up one, a blank row
  comes in below. The top row is empty in happy and love, so nothing is cut. A 1-pixel hop would turn the
  outline into half blocks and bring the thin lines back (design-t26 section 4), so it is ruled out.
- A shake is one cell = 1 pixel, into the 2-cell gap. The text does not move.
- Closed eyes are the half-block cells sleepy already has. No frame adds a half block outside the face.
- `FIXED`, `FACES` and `TERMINAL` stay untouched, so the comparison with `sprites.js` still holds.

## 2. Structure

New `src/prompt_goblin/animate.py`, imported only for `--animate`:

```python
TICK = 0.2
MOVES = {"ok": ((14, None, 0, 0), (1, LIDS, 0, 0)), ...}        # None = the mood's own face
def frame(mood, level, tick) -> tuple                           # (8 rows, cells right); pure
def play(load, out, env, sleep=time.sleep) -> None              # load() -> (mood, head); see section 3
```

- `sprites.py`: `rows(mood, level, face=None)`, and `beside` split into "does it fit" and "put the text
  beside the rows", so both commands share them. Its output does not change.
- `cli.py`: `status` gets `--animate`. `cmd_status(animate=False)` first runs `play` if asked, then its
  present body, unchanged. The two `head` lines move into a helper that both use.
- `test_hotpath.py`: `prompt_goblin.animate` joins `FORBIDDEN`.

## 3. The loop

Each tick: read the state, check that the sprite still fits, build the block, write it if it changed, sleep.

- **Drawing:** in the normal screen. The cursor waits on the line below the goblin; a redraw goes 8 rows up
  and writes over the old block. After each sprite row `ESC[K` clears what is left of a shake or of longer text.
- **Flicker:** each frame is one write, nothing is blanked first, and an unchanged block is not written.
- **Mood change:** followed. `state.load_state()` each tick is one small file read and never writes; saves are
  atomic, so it never sees half a file. A new mood shows within about one tick and restarts its loop. The
  counters update too. The `color` setting is read once at the start.
- **End:** erase the block, then the normal `goblin status` runs. Scrollback keeps one still goblin with
  events and paths, as if `--animate` had not been given.
- **Nothing is written** to state or the event log by the command. The shell hook logs it as a command, with
  its duration, like any other.
- **CPU:** about 0.6% of one core in the busiest mood, panic (checked: 0.06 s in 10 s).

## 4. Cursor and signals

**The cursor is hidden only inside a frame:** the write starts with "hide" and ends with "show". Between frames
it is always visible, so there is no clean-up that a signal could skip. The final erase sends "show" once
more, because the tty drops unread output on Ctrl-C and that can be the end of a frame (slow terminal).

| Event | Result |
|---|---|
| Ctrl-C | erase, normal status, exit code 0 (checked). It is the normal way to stop, and `goblin` always exits 0 |
| a second Ctrl-C | ignored until the process ends, so it cannot cut off the status |
| SIGTERM, SIGHUP, SIGKILL | dies by the signal, no handler; cursor visible, last frame stays (checked) |
| exception in the loop | erase, traceback if `GOBLIN_DEBUG=1`, normal status |
| terminal closed | the process ends (checked) |
| Ctrl-Z, `fg` | stops normally with a visible cursor. A SIGCONT handler only sets a flag: the next frame is a new block below, and nothing is erased before it is drawn, so the shell's lines stay (checked) |
| `bg`, or started with `&` | not in the foreground (`tcgetpgrp`) → stops playing, prints the normal status once (checked) |

Limit: a kill in the middle of a frame write can leave the cursor hidden or a colour on. This window is very
short unless the terminal has stopped reading (for example Ctrl-S). `reset` fixes it.
An old frame can stay above the normal status if two Ctrl-C arrive in the same millisecond, if the terminal
had read only part of a frame, or if Ctrl-C hits right after the first frame. The status itself is complete.
With a half-read frame the erase can also go a few lines too far up, over the shell lines above the goblin.

## 5. When it does not play

`--animate` then prints the normal `goblin status` once and exits 0, with no message:

- every case where status shows no sprite: pipe or file (byte for byte the plain text), `NO_COLOR`,
  `color = false`, no 256 colours, not encodable, too narrow;
- fewer than 9 rows high, or not in the foreground.

The size is checked each tick. If the window becomes too small while playing, it stops the same way (checked).
A terminal that re-wraps the old lines can leave a strip of the old goblin above.

**tmux and GNU screen:** only cursor up, erase line, erase below and cursor show/hide are used, all common
codes. Not tested in either; tmux is not installed here.

**Accessibility:** there is no standard reduced-motion setting for terminal programs. The motion is opt-in,
small, at most 2.5 left-right cycles per second, with no large flashing areas. `NO_COLOR` or plain
`goblin status` stays still. README says so, because screen readers may re-read redrawn lines.

## 6. Tests (no long sleeps)

- `frame()` is pure. For each mood and tick: 8 rows of 16 cells, the expected loop, half blocks only where the
  still face or sleepy has them (moved with the rows), and a hop keeps every row intact.
- `play()` with a fake `sleep` that changes the mood, the size or raises `KeyboardInterrupt` on a given tick.
- Pty: a small driver sets `animate.TICK = 0.01` and calls `cli.main`; no hidden environment variable. Tests wait
  for text, not time, and **must keep reading**, because a full pty buffer blocks the child in mid-frame.
  A tiny screen model (about 20 lines) replays the output; the final screen must equal plain `goblin status`.
- Job control through a real zsh and bash: Ctrl-Z, `fg`, `bg`, `&`.
- Existing status tests are not edited.

## 7. Rejected

| Alternative | Why not |
|---|---|
| Alternate screen | Simpler resizing, but hides the user's history and needs a guaranteed exit |
| Cursor hidden for the whole run | Needs handlers for signals and Ctrl-Z, and SIGKILL still leaves it hidden |
| Events and paths below while playing | Long event lines wrap, so "go up N rows" would be a guess |
| Keyboard echo off | A crash could leave the terminal without echo; the gain is small (section 8) |
| `curses` | May be missing from a Python build; takes the whole screen |
| File watching | One small read per tick is enough |

## 8. Risks

- Typing while it plays shows the letters below the goblin until the next redraw. Enter pushes the picture down
  a line; several quick ones can leave a strip of the old goblin. Ctrl-C normally discards what was typed.
- The blink and the hop have not been seen in a real terminal. The owner looks before the merge (T27b).
- A mouse selection may be lost at a redraw (depends on the terminal).

## Owner decisions

**Approved 2026-12-20: all six as recommended, including following the mood while playing.**

1. **Motion:** the table in section 1, with blinking only for ok and a one-row hop for happy and love?
   *Recommended: yes.* Smaller option: no hop, so happy and love stand still.
2. **Follow the mood while playing?** *Recommended: yes*, it costs one small read per tick. Note: you turned down
   a `goblin watch` command earlier, and this comes close to it. If you still do not want that, the mood is read
   once at the start.
3. **After Ctrl-C:** replace the animation with the normal `goblin status` output, events and paths included?
   *Recommended: yes.* Alternative: leave only the goblin and its two lines.
4. **Cursor:** leave it visible on the line below the goblin? *Recommended: yes*, so there is nothing to restore.
   Alternative: hidden while playing, with more code and no protection against SIGKILL.
5. **Exit code after Ctrl-C:** 0? *Recommended: yes.* Alternative: 130, the usual code for Ctrl-C.
6. **Web demo:** leave it as it is, with only the panic shake? *Recommended: yes.* Adding the blink and the
   hop there would be a separate task.
