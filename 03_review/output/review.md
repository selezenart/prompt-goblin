# Review: build round 5, fix round 3 (`git diff af16deb..HEAD`, commit 552c97a)

Scope: `src/prompt_goblin/hooks/zsh.sh` (`__goblin_alrm_free`), `tests/test_hook_zsh_idle.py`, and the T10 note "Fix round 3".
I ran `pytest tests/test_hook_zsh_idle.py tests/test_hook_zsh.py`: 37 passed. The coordinator reports the full suite at 471 passed, 1 skipped, 1 xfailed.

## Verdict: APPROVED

Counts: blocker 0, should-fix 0. 3 nits are carried over below; none blocks.

## Previous should-fix N1 (probe file in shared /tmp): fixed
- **The race is closed.** The probe now lives in `${XDG_STATE_HOME:-$HOME/.local/state}/prompt-goblin`. That is the same directory Python's `state.state_dir()` uses, including the fallback when the variable is relative. Before the probe is opened, the directory must pass the glob qualifier `(N/f:0700:U)`. I verified it in zsh 5.9:
  - a real 0700 directory owned by the user passes;
  - a 0755 directory fails;
  - a symlink to a 0700 directory fails, because qualifiers test the link itself;
  - a 1700 directory fails.

  Other users cannot create entries in a directory that passes this check. The file is opened with `sysopen -o excl,creat,nofollow -m 600`. A pre-existing name, whether a regular file, a symlink or a FIFO, makes the open fail with no fallback, so live sleep stays off, and the planted entry is not removed because it is not ours. The new test plants a symlink to a FIFO at the exact probe name and is red without `excl,nofollow`.
- **zsh/system missing:** `zmodload … || return 1`, so live sleep stays off.
- **Nothing printed:** every step that could fail sends stderr to `/dev/null`. The glob uses `N`. `exec {fd}>&-` produces no output.
- **Cleanup:** after a successful open, both branches close the fd and then `rm` the file. The new test checks that no `.alrm-probe-*` file is left behind.
- **Permissions:** the hook never runs chmod. It only creates the directory (`mkdir -m 700`) when the path does not exist and is not a symlink. An existing directory that is not 0700 or not the user's own is left as it is, and live sleep stays off.
- **Cost:** the `$(umask)` fork is gone. What remains is one `command rm` per shell start, plus `mkdir` only the first time.

## Carry-overs (nits, not blocking)
1. `src/prompt_goblin/hooks/zsh.sh:92`: `command rm` forks once per zsh start. `zmodload zsh/files` with `zf_rm` would avoid the fork.
2. `src/prompt_goblin/hooks/zsh.sh:87`: when `~/.local/state` is missing, `mkdir -p ${d:h}` creates it with the user's umask. Python's `ensure_private_dir` would create it as 0700. This is harmless, because `prompt-goblin/` itself is still 0700, but the two code paths create different permissions.
3. Carried from the previous review, N4: `tests/test_cli_init_bash.py:11` and the e2e files resolve goblin via `Path(sys.executable).parent`. Correct for venvs and CI, but not for `pip install --user`. `sysconfig.get_path("scripts")` with a `shutil.which` fallback would cover that.
