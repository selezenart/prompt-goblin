# 04_test - test against acceptance criteria

One job: write and run tests for this round against the acceptance checks in `tasks.md` and SOW section 12. Writes test files only, never production code.

## Inputs
- Working (this run): `../01_architecture/output/tasks.md` (this round's tasks), the code at repo root
- Reference (every run): `../00_brief/SOW.md` (sections 11-12)

Do NOT load: `03_review/output/`.

## Process
1. Run `python3 -m pytest -q` and any pty hook tests in scope.
2. Mark criteria that need a person or a 42 machine as manual, with exact steps.

## Outputs
- `test-report.md` -> `output/`: pass/fail per criterion, with command output for failures.

## Check
`output/check.md`, first line `pass` or `fail: <why>`.
