# prompt-goblin - the pipeline

The flow in one line: brief it, design it, build it task by task, then review and test each round.

| Stage | Job |
|---|---|
| `00_brief` | what we build and why |
| `01_architecture` | design plus independent task list |
| `02_build` | implement one task each |
| `03_review` | review the round's diff |
| `04_test` | test against acceptance criteria |

Each stage's own `CONTEXT.md` holds its inputs, outputs and check.

Factory (stable): `00_brief/SOW.md` is the single home for requirements and the event contract (section 6). Nothing copies it; everything links to it.
Product (new each round): each stage's `output/`, plus code at the repo root.

Status is whatever exists: a stage is complete when its `output/` holds an artifact and any `check.md` there says pass. `.gitkeep` does not count.
