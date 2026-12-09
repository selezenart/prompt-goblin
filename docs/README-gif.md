# Recording docs/goblin.gif

The README points to `docs/goblin.gif`. The file does not exist yet: the owner records it once the code works.

Suggested shot list (about 15 seconds, small terminal, e.g. 70x12):

1. A clean prompt with the goblin: `(o . o)`.
2. `true` then `make` (happy), then `false` (sad, with `[1]`).
3. `goblin pet` (love).
4. Optional: wait for idle with `idle_minutes = 0.1` in the config to show the goblin falling asleep.

Option A, asciinema + agg:

    asciinema rec goblin.cast
    agg goblin.cast docs/goblin.gif

Option B, vhs: write a `goblin.tape` file with `Output docs/goblin.gif`, a few `Type` and `Enter` lines, then run `vhs goblin.tape`.

Keep the file under about 1 MB. Do not show a real username, repo name or commit message in the recording.
