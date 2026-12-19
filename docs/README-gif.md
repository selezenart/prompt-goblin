# How docs/goblin.gif is made

The GIF shows the web demo ([prompt-goblin-demo](https://github.com/selezenart/prompt-goblin-demo)) playing its fixed 19-second show. A script makes it, so nobody has to record a screen:

```bash
node _tools/record_demo_gif.mjs
```

- Needs Node 22 or newer, Google Chrome, and the demo checked out next to this repo (or `--demo DIR`).
- It uses an invisible Chrome with a throw-away profile and the network blocked, and its own clock, so the timing is the same every time. It takes about a minute.
- The result is about 1280x842 and 130 KB. Keep it under 1 MB.
- Run it again after the demo's look or its show changes, and look at the result before committing.
