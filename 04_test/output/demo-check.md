# T24g: demo check

| Check | Result | How |
|---|---|---|
| Look against the design | pass | owner, 2026-12-20 |
| Opened from disk, network blocked, fonts included | pass | headless Chrome, by `_tools/record_demo_gif.mjs` |
| All moods, live sleep, wake with snort, no console errors | pass | real browser over local http |
| 320 px wide: no sideways scroll, typing field usable | pass | emulated size in a real browser |
| Keyboard only: focus, history, Ctrl-C | pass | automated tests; focus on load seen in a real browser |
| Reduced motion | pass | automated tests only |
| Real phone, especially Android keyboards | not checked | owner |
| Screen reader | not checked | status line text covered by tests |
| `docs/goblin.gif` | pass | made by script, decoded and looked at frame by frame (6 samples) |
| itch.io upload | open | owner |
