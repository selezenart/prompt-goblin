# 01_architecture - design plus task list

One job: turn the SOW into a design and a list of tasks that implementers can build independently.

## Inputs
- Reference (every run): `../00_brief/SOW.md`

Do NOT load: code, other stages' outputs, the original SOW in Downloads.

## Process
1. If the SOW is missing, stop and say so.
2. Write `design.md`: modules and their interfaces (function signatures), data shapes (state.json, config cache, event lines), hook control flow for zsh and bash, error handling, how each SOW acceptance criterion is met. Name open questions instead of guessing.
3. Write `tasks.md`: tasks grouped by SOW milestone. Each task has an id (`T01`...), goal, files it owns (no two parallel tasks own the same file), dependencies, acceptance checks (commands to run), and whether it needs the owner (e.g. timing on a 42 machine).

## Outputs
- `design.md` -> `output/`
- `tasks.md` -> `output/`

## Check
The owner reads both and approves or edits in place. Record the verdict as the first line of `output/check.md` (`pass` or `fail: <why>`).
