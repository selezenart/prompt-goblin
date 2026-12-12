# Test report - round 12 (T22f, T24c, T24d)

Verdict: PASS

Scope: branch `build/round-12` (prompt-goblin) and `build/t24-sprites-engine` (demo repo). Targeted runs only, as asked; the full suite was not run.

## Automated

| Command | Result |
|---|---|
| `pytest tests/test_r11_glance_e2e.py tests/test_hotpath.py tests/test_status_doctor.py -q` | 42 passed |
| same e2e file with `GOBLIN_TEST_BASH=/bin/bash` | 19 passed |
| `node --test` in the demo repo | 47 passed, 0 failed |

## Manual pty runs (real goblin CLI, real zsh and bash, temp HOME/XDG, no real home)

A stub `osascript` was first on PATH and `TERM_PROGRAM` was unset; it was never called in any run.

| Case | zsh | bash |
|---|---|---|
| grow event, next command: glance face once, then normal mood | pass | pass |
| wilt event appended after that: worried glance once, then normal | pass | pass |
| failing command first: sad face, glance postponed, shown once the mood is ok again | pass | pass |
| `garden_glance = false`: never shown | pass | pass |
| `plant_side = "left"`: left face `(^ v ^ )` once | pass | pass |

## Cross-repo (commit-garden writer -> prompt-goblin reader)

commit-garden's own `append_event` (pure writer, no Qt) wrote a `grow` and a `wilt` line (payload shape as in `_emit_garden`) to a temp log; file mode 0600. `glance.read_garden` accepted them: first run jumps to the end, a read from offset 0 returns the newest event (`wilt`, null x/y accepted). The Qt part (`widget_center`) was not exercised (needs Qt windows); coordinates were given by hand.

Note: the commit-garden checkout was on branch `web/browser-toy`, not `feature/v1.1-garden-events`; `writer.py` is identical on both (empty diff).

## Gaps
- No new tests: the existing e2e file already covers every A.8 case, and the manual run found nothing it misses.
- Real macOS terminal/X11 window lookups (T22g) stay manual.
