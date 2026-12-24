# prompt-goblin - workspace entry

A tiny goblin face in the shell prompt that reacts to exit codes, commands and idle time, and writes the shared `useless-friends` event log. Leaves as: a pipx-installable Python package (this repo).

## Where things live

| Path | What it holds |
|---|---|
| `00_brief/` | the SOW (what we build, for whom, constraints) |
| `01_architecture/` | architect → `output/design.md`, `output/tasks.md` |
| `02_build/` | implementers → code at repo root + one note per task in `output/` |
| `03_review/` | reviewer → `output/review.md` (runs in parallel with 04) |
| `04_test/` | tester → `output/test-report.md` (runs in parallel with 03) |
| `_tools/` | scripts; `python3 -I _tools/links.py` checks every link and input path |
| `src/`, `tests/`, `pyproject.toml` | the product code (created in 02) |

Deliberate break from ICM layout: product code lives at the repo root, not in `02_build/output/`, because pipx, pytest and CI expect it there. `02_build/output/` holds only task notes.

## Route by what just happened

| If | Go to | Then stop at |
|---|---|---|
| starting, or the SOW changed | [01_architecture](01_architecture/CONTEXT.md) | owner approves design + tasks |
| design approved | [02_build](02_build/CONTEXT.md), one implementer per task | task tests green |
| a build round finished | [03_review](03_review/CONTEXT.md) + [04_test](04_test/CONTEXT.md) in parallel | both `check.md` say pass |
| review or tests failed | back to 02 with the findings file | re-run 03 + 04; after 3 rounds ask the owner |
| asked for status | scan `*/output/` and every `check.md` | report what exists |

## Current state

- 00_brief: SOW rev. 2.3 approved by owner, 2026-12-11 (rev. 2.2: 2026-12-09).
- 01_architecture: approved 2026-12-09 (`01_architecture/output/check.md` = pass).
- 02_build: rounds 1-3 and 5-12 merged to `main` (#1, #3-#12); rounds 13-14 merged (#14, which includes #13). Round 4 (T08 timing gate) deferred by owner 2026-12-10. Demo repo `prompt-goblin-demo`: T24c-T24f merged (its #1, #3). T24g: look approved by the owner, `docs/goblin.gif` made by `_tools/record_demo_gif.mjs` (`04_test/output/demo-check.md`); itch.io upload done. T26 design approved 2026-12-20 (`01_architecture/output/design-t26.md`); round 15 (T26a) merged (#15). T26b, first look: right mood, dark lines between rows; then thin lines at the outline; round 16 fixes both (terminal sprite differs slightly from the demo, approved by the owner), look approved by the owner (`04_test/output/manual-pixels.md`); round 16 merged (#16). Owner chose `goblin status --animate` (T27, `01_architecture/output/design-t27.md`, approved 2026-12-20); round 17 built T27a (review approved), look approved by the owner (T27b); merged (#17). T28 (greeting on a new terminal, `greet = true`) merged (#18); owner turned it on, first look fine. Round 19 (`build/round-19`): T29, the pixel goblin redraws when the mood changes and wakes up with a fresh mood (`design-t29.md`, approved 2026-12-20); built, review approved, owner's look fine (T29b); waits for merge. T30 (pinned top area) dropped 2026-12-21: macOS Terminal lost scrollback and scrambled `less` in the owner's checks. Round 20 (`build/round-20`): T31, the greeting goblin moves until the first command (owner: "Do it", 2026-12-21); merged (#19, #20), goblin reinstalled. T31b, owner's look: the greeting moves, but old pictures stay on screen and the small face stays beside the big one. Round 21 (`build/round-21`): T32, the goblin always sits above the current prompt, moving, and vanishes on Enter (transient prompt); small face hidden while it shows (owner's choice 2026-12-21). Owner: T22g (glance check by eye), campfire SOW §6 copy, T21, T02/T08 on a 42 machine. Round 21 (T32a, branch `build/round-21`): in zsh the pixel goblin sits above the current prompt, moving, and goes at Enter; simpler version without a Ctrl-C trap plus the last crash fix; reviewer approved 2026-12-22 (no shell death in the builder's and the reviewer's stress runs); push and PR approved by the owner 2026-12-22 (T32b, `04_test/output/manual-pixels.md`); merged (#21), goblin reinstalled 2026-12-22. Round 22 (T33, branch `build/round-22`): Ctrl-C takes the old goblin away (owner's request after a look at the installed version); suite green on macOS, T31/T32 tests run on Linux in local containers, because the GitHub checks do not start (account billing); look approved by the owner 2026-12-22, merged (#22). Round 23 (T34, branch `build/round-23`): `autostart = false` plus `goblin start` / `goblin stop` (owner's request 2026-12-22); suite green on macOS; installed with pipx; merged (#23). GitHub checks are started by hand only since 2026-12-24 (branch `ci/manual-only`): the owner does not pay for Actions minutes; run the suite locally before every push. T24g done 2026-12-24: the itch.io page is public and offers prompt-goblin 0.1.0 as a free download. Round 24 (T35, branch `build/t35-plant-glance`): the moving pixel goblin looks at commit-garden's plant for one prompt (owner's request 2026-12-24), and his love face gets heart eyes and a small smile (also in the demo repo, branch `build/heart-eyes`), version 0.1.1; after the merges the download on itch.io needs the new file and file name, and the browser demo needs a new zip.

## The one rule

Nothing moves to the next stage until the last one's check passes. Agents never push or merge; the owner does.
