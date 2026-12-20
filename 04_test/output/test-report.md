# Test report: T28a (build/round-18, greeting of a new terminal)

Verdict: **PASS** (no bugs found; two wording notes below)

Method: real `.venv/bin/goblin`, real zsh (/bin/zsh), bash 3.2 (/bin/bash, the only bash installed), pexpect ptys, isolated
HOME/ZDOTDIR/XDG_*/USELESS_FRIENDS_EVENTS under a scratch dir. Full suite not run (owner's run is going).
New tests: `tests/test_t28_acceptance.py`, 4 passed in 1.7 s. Existing `test_greet.py` (26) was read, not re-run in full.

| Item | Result | Evidence |
|---|---|---|
| Greets once per new pty (zsh, bash 3.2) | pass | 1 greeting (counters line) at the first prompt in each |
| Silent after `source rc` | pass | 0 greetings, both shells |
| Silent after `exec zsh` / `exec bash` | pass | 0, both |
| Nested shell (`zsh -i`, `bash -i`) | pass | 0, both |
| `zsh -c` / `bash -i -c` | pass | 0 |
| Output to a file or a pipe | pass | 0 bytes in file and in `\| wc -c`, both shells |
| tmux | not checked | tmux is not installed |
| Inherited `GOBLIN_GREETED_TTY` from another terminal | pass | bogus value greets once; empty value greets once (new test) |
| greet off / key missing | pass | 0 greetings |
| Narrow window (30 cols) | pass | two text-face lines, no pixel rows |
| NO_COLOR=1 | pass | two text-face lines |
| Latin-1 locale (en_US.ISO8859-1) | pass | text face, no traceback, no replacement characters (new test); C locale gives the pixel goblin, fine |
| Python 3.9.6 (/usr/bin/python3, no pytest) | pass | `cli.main(['status','--brief'])` prints the 2 lines, rc 0; `cli.main(['init','zsh'])` prints `__GOBLIN_GREET=1` with greet = true; no errors |
| Start-up cost, median of 11 spawns to first prompt (ptys, suite running in parallel, so noisy) | pass | zsh off 206 ms, on 240 ms; bash off 206 ms, on 245 ms; about +35 ms, matches the design |
| Nothing written by the greeting | pass | greet on vs off: same file names in the isolated tree (config.toml differs only by its own text); `test_greet.py` also checks sizes and mtimes |
| `init zsh`/`bash` with greet off vs base (HEAD~1) | pass, see note 1 | header gains only `__GOBLIN_GREET=`; the rest is the two new hook lines |
| No leftover processes | pass | pgrep: only the owner's `status --animate` (pid 12757, untouched) and the owner's suite run |

## Notes
1. Acceptance says the init output with greet off "differs only by the `__GOBLIN_GREET=` line". Strictly it also gains the hook's
   comment line and one `if` statement (a no-op when off, identical in both hooks by design). Wording, not a bug.
2. Greeting under `set -u` was not run in a real shell; the hook uses `${__GOBLIN_GREET-}` and `${GOBLIN_GREETED_TTY-}`, which is safe by reading.
