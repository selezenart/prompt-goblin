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
- 02_build: rounds 1-3 and 5-10 merged to `main` (#1, #3-#9). Round 4 (T08 timing gate) deferred by owner 2026-12-10. Round 11 (v1.1: T22a, T22c, T22d, T22e, T24a) on `build/round-11`: reviewed (2 fix rounds, APPROVED) + tested: pass. Next: round 12 = T22f (wire the glance), demo repo + T24c/T24d; commit-garden writes `garden` events on its branch `feature/v1.1-garden-events` (T22b, T25 done there; integration 8/8). Owner: campfire SOW §6 copy, T21, T02/T08 on a 42 machine. Later: T26. Known broken link: `docs/goblin.gif`.

## The one rule

Nothing moves to the next stage until the last one's check passes. Agents never push or merge; the owner does.
