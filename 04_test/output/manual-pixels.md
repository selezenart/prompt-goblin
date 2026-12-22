# T26b: the pixel goblin in a real terminal (owner's check by eye, 2026-12-20)

`goblin status` in the owner's terminal on macOS, dark background, from screenshots.

| Look | Mood | Seen | Change |
|---|---|---|---|
| 1 | sad | dark lines above ears, eyes, mouth and chin | `▀` no longer used |
| 2 | sad | those gone; thin light lines under the ears and beside the neck | ears end lower, chin corners cut |
| 3 | sad | those gone; thin lines at the head strip, ear tips and chin | outline and chin without half blocks |
| 4 | ok | outline and chin clean; a faint line under the mouth remains | none: **approved by the owner** |

Why the lines appear: `01_architecture/output/design-t26.md`, section 4.

Not looked at: the moods happy, panic, sleepy and love in their final form, a light background, other
terminals, tmux, Linux.

## T27b: `goblin status --animate` (owner's check by eye, 2026-12-20)

In the owner's terminal on macOS: the moves, the live mood change from a second window, and Ctrl-C.
Result: **approved by the owner** ("everything works"). No thin lines, flicker or speed problems reported.

Not looked at: tmux, GNU screen, Linux, a light background.

## T29b: redraw on mood change and the whole-cell "z" (owner's check by eye, 2026-12-20)

In the owner's terminal, with `redraw = true`, the repo version loaded into the running shell: `goblin pet`
drew the love goblin once, `goblin sleep` the sleepy one with the new "z". Result: **works** ("now everything
works"). The owner then asked for the goblin to be replaced in place instead of a new picture (next round).

Not looked at yet: the wake-up greeting in a new window (needs the installed version), bash, tmux.

## T32b: goblin above the current prompt (2026-12-22)
The owner got the trial commands for the repo version and the list of what to expect, and answered "Push and open PR". No details
of the look were given. Not looked at: Linux, tmux, real zsh plugins.

## T33: Ctrl-C takes the old goblin away (2026-12-22)
First look: the old goblins were still there, because the window ran the installed (older) version. After the branch version was
installed with pipx, in a new Terminal window: **works** ("yes everything works fine now").
