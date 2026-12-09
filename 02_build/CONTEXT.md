# 02_build - implement one task each

One job: implement one task from `tasks.md`.

## Inputs
- Working (this run): `../01_architecture/output/tasks.md` (only your task's entry)
- Working (fix rounds): `../03_review/output/review.md`, `../04_test/output/test-report.md`
- Reference (every run): `../01_architecture/output/design.md`, `../00_brief/SOW.md`

Do NOT load: other tasks' notes, files your task does not own.

## Process
1. If `01_architecture/output/check.md` does not say pass, stop.
2. Edit only the files your task owns (code at repo root: `src/`, `tests/`, `pyproject.toml`).
3. Python 3.9 syntax, standard library only at runtime.
4. Run the task's acceptance commands.

## Outputs
- `T{NN}.md` -> `output/`: what changed, commands run and their result, anything left open.

## Check
The task's acceptance commands pass; the note says so with the output.
