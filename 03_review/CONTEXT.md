# 03_review - review the round's diff

One job: review this build round's changes for correctness, security, design fit and readability. Read-only on code.

## Inputs
- Working (this run): the round's diff (`git diff` against the round's base), `../02_build/output/T*.md` for this round
- Reference (every run): `../01_architecture/output/design.md`, `../00_brief/SOW.md` (sections 5-8 especially)

Do NOT load: `04_test/output/`.

## Process
1. Check against the SOW: `$?` handling, no full command line in argv, never raising into the shell, file permissions, event contract, Python 3.9 syntax, stdlib-only runtime.
2. One finding per line: file:line, severity, problem, fix.

## Outputs
- `review.md` -> `output/`

## Check
`output/check.md`, first line `pass` (APPROVED, no open findings) or `fail: <why>`.
