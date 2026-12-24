# prompt-goblin

A tiny goblin face in your shell prompt. It is happy when commands work, sulks when they fail, panics at `norminette` errors and falls asleep when you leave it alone. It is almost useless, and that is the point.

![the goblin reacting to commands](docs/goblin.gif)

It also writes a small shared event log (see "Event contract v1" below) that other "useless friends" tools, such as commit-garden, can read. It never touches the network.

> Status: early version (0.1.1). Developed on macOS with zsh; the tests also cover bash and can run on Linux.

## Install

You need Python 3.9 or newer and zsh or bash. Download the `.whl` file from the [latest release](https://github.com/selezenart/prompt-goblin/releases/latest) and run `pipx install <file>`, or clone this repo and run `pipx install .` in it as below.

### macOS

    brew install pipx        # or: python3 -m pip install --user pipx
    pipx install .

### 42 Linux machines (no root)

    python3 -m pip install --user pipx
    python3 -m pipx ensurepath
    pipx install .

Make sure `~/.local/bin` is on your `PATH`. Open a new shell after `ensurepath`.

### Windows (WSL)

Use a WSL shell and install as for Linux. Log in to the WSL home and keep everything there: never run it from, or store its files under, `/mnt/c`.

## Turn it on

Add this to the end of `~/.zshrc` (or `~/.bashrc` for bash, using `bash` instead of `zsh`):

    command -v goblin >/dev/null && eval "$(goblin init zsh)"

Put it last. Other tools that change `PROMPT_COMMAND`, `TMOUT` or your prompt after it can undo what the goblin does. If `goblin` is not on `PATH`, the line does nothing.

By default the goblin shows in `RPROMPT` (zsh) or as a prefix of `PS1` (bash). The hook always sets `GOBLIN_SEGMENT`, and exports `GOBLIN_SEGMENT_PLAIN` (same text, no colour, no shell wrappers).

To see the goblin once when a terminal opens, set `greet = true` in the config file (see Configuration). It shows in each new window, tab, tmux pane or IDE terminal, never again in the same terminal (not after `source ~/.zshrc`, `exec zsh` or a nested shell). The new terminal also wakes the goblin with a fresh `ok` mood (counters stay). It costs about 35 ms at start-up. With powerlevel10k's instant prompt, leave it off: p10k warns about output during start-up.

In zsh, `redraw = true` puts the pixel goblin and its two lines above every prompt, moving (blinking, hopping, shaking, by mood) while you think or type. When you press Enter, the prompt is redrawn without it before the command runs, so one goblin is on screen (above the newest prompt) and none stays on finished lines or in the scrollback. After Ctrl-C the old goblin's rows are deleted by the next prompt hook (a plain print of cursor codes; nothing of ours runs at the Ctrl-C itself), the cancelled line stays, and the new prompt gets a new moving goblin. The exit badge `[n]` stays alone in `RPROMPT` while the goblin shows. After a mood change the next prompt shows the new mood. After the sleepy time (`idle_minutes`) it goes still with its "z" face and nothing runs.

Only the shell draws it, so typing, completion and editing work as usual. It costs one short helper process (a `zsh` that sleeps) per prompt and no extra Python process. With `greet = true` and `redraw = true` the greeting is this goblin; where it cannot move, zsh prints the still greeting. bash keeps the still greeting, and with `redraw = true` it draws the picture once after a command that changed the mood.

The small face is used instead (as with `redraw = false`) in a terminal without colour (`NO_COLOR`), with `color = false`, under 14 lines high, too narrow for the two lines, with `placement none`, with powerlevel10k or starship, when a later prompt hook rebuilds `PROMPT`, when the prompt plus the edit buffer (long wrapped lines count) leave no room for 8 more rows, and at a prompt where a background job is still running (a stopped job does not count).

Known limits: with a `precmd` function or a `TRAPINT` of your own the old goblin stays above the cancelled line (we cannot know what they print first); if Ctrl-C hits while zle is in the middle of drawing a line longer than one row (about 1 in 60 such cancels at 0.4 s frames) a blank row or a few goblin rows can stay, and so can the same after an Enter that is already queued when Ctrl-C is pressed (the terminal echoes it first and the wipe is one row off); and a Ctrl-C that lands in the few milliseconds while the goblin changes frame is ignored on purpose (the line stays; press it again; about 1 in 200 at the real frame rates). In a Ctrl-R search a lost Ctrl-C can also leave the goblin still until the next Ctrl-C, Ctrl-G or Enter. A completion list taller than the window makes zsh draw the prompt again below it, and 8 goblin rows can end up in the scrollback. Enter in a widget that asks a question on the same line (`read-from-minibuffer`) or in your own `accept-line` that sometimes keeps editing hides the goblin until the next Enter. Leaving a nested `zsh` with Ctrl-D on an empty line leaves its goblin above the outer prompt, because zsh runs no hook there. A widget that prints text with `zle -I` leaves the old goblin above its output. We wrap `accept-line` and `send-break` once, at the first prompt after the hook is loaded, and keep your own or a plugin's widget behind our wrapper; a plugin that wraps them again later simply sits on top. One case is not handled: if a plugin saved an older copy of our wrapper and you then `source` your rc file again, we may decide not to wrap again; Enter still takes the goblin away through `zle-line-finish`, unless a `zle-line-finish` hook of your own fails, and `exec zsh` makes it right. Nothing of ours touches zle's list of watched files from a signal trap (the sleepy-time timer only stops the ticker process); the tick handler removes itself in the normal flow.

### Start it only when you want

With `autostart = false` in the config file, `eval "$(goblin init zsh)"` (or `bash`) in your rc file loads only a small shell function `goblin`: no hooks, no `TMOUT`, no `GOBLIN_*` variables, no goblin, no small face, nothing recorded. In any shell, `goblin start` switches the goblin on in that shell (it shows at the next prompt, with your `greet` and `redraw` settings) and `goblin stop` switches it off again. Stop leaves the shell as it was: your `PROMPT`/`PS1`, `RPROMPT`, hooks, widgets, `TMOUT` and traps, the ticker process and its file are gone (in bash, `bash-preexec` itself stays loaded; our functions leave its arrays). Start and stop work any number of times, also after `source ~/.zshrc`; with `autostart = false` a re-source neither starts nor stops a running goblin. The function also exists with the default `autostart = true`. Everything else (`goblin status`, `goblin pet`, ...) goes to the program. An alias called `goblin` is removed when the function is defined. `command goblin start` (the program without the shell function, for example in a script) only prints a hint and exits with 1. `goblin doctor` says "off, run `goblin start`" instead of warning. In zsh, if a plugin wrapped `accept-line` or `send-break` on top of ours while the goblin was on, stop leaves a small pass-through function behind so that the plugin's chain keeps working.

## Using it with a prompt framework

If your theme rebuilds the prompt on every draw, turn the default placement off and put the goblin in yourself. Set this before the `eval`:

    export GOBLIN_PLACEMENT=none

The recipes below are drafts and still need to be checked on a real setup.

### oh-my-zsh

Keep the `eval` line after oh-my-zsh is loaded. In `.zshrc`, after the `eval`:

    RPROMPT='$GOBLIN_SEGMENT'" $RPROMPT"

This needs `prompt_subst`, which oh-my-zsh turns on. The goblin hook never changes shell options itself.

### starship

Use a `custom` module that prints the plain text (starship does its own colouring):

    [custom.goblin]
    command = 'printf "%s" "$GOBLIN_SEGMENT_PLAIN"'
    when = 'test -n "$GOBLIN_SEGMENT_PLAIN"'
    format = '$output '

Then add `${custom.goblin}` to your `format`.

### p10k (powerlevel10k)

Define a custom segment in `~/.p10k.zsh` and add `goblin` to `POWERLEVEL9K_RIGHT_PROMPT_ELEMENTS`:

    function prompt_goblin() {
      [[ -n $GOBLIN_SEGMENT_PLAIN ]] && p10k segment -t "$GOBLIN_SEGMENT_PLAIN"
    }

## Moods

| Mood | Face | When |
| --- | --- | --- |
| ok | `(o . o)` | default |
| happy | `(^ v ^)` | exit 0 and the command is in `happy_commands`, or `git push` |
| love | `(^ 3 ^)~` | `goblin pet`, `goblin feed`, or a successful commit |
| sad | `(; _ ;)` | non-zero exit (including 127, command not found) |
| panic | `(O _ O)!` | `norminette` fails, segfault (139), or `rm` with both `-r` and `-f` |
| sleepy | `(- . -) z` | you were idle for `idle_minutes` |
| snort | `(o . O)*snort*` | one prompt, right after waking up |

If several things happen at once: panic beats sad, then love, happy, ok. A mood fades back to ok after `mood_decay_prompts` prompts. An empty Enter changes nothing. Ctrl-C and Ctrl-Z (exit 130, 146, 148) do not change the mood. A non-zero exit shows a `[n]` badge.

There is one goblin for all your open shells, so `goblin pet` in one terminal shows in the others.

In zsh the goblin falls asleep while you watch (if you have no `TMOUT` or `TRAPALRM` of your own). In bash it cannot redraw, so you see the snort on the prompt after the idle gap.

## Commands

| Command | What it does |
| --- | --- |
| `goblin init zsh` / `goblin init bash` | prints the hook script |
| `goblin pet`, `goblin feed` | love mood and a cute line |
| `goblin sleep` | forces sleepy |
| `goblin status` | the pixel goblin, mood, last events, file paths |
| `goblin status --animate` | the goblin with small moves (blink, hop, shake) until Ctrl-C, then the normal status |
| `goblin status --brief` | only the pixel goblin with the mood and counters lines |
| `goblin doctor` | checks the hook, file permissions, timing and versions |

`goblin prompt` and `goblin record` are called by the hook; you do not run them yourself.

In a colour terminal that is at least about 66 columns wide, `goblin status` draws the goblin for the current mood beside the first two lines. With `color = false`, `NO_COLOR`, a terminal without 256 colours, a narrow window or a locale without block characters, it prints the text face instead; piped or redirected output is plain text without a face.

`goblin status --animate` plays the goblin with small moves beside the same two lines until Ctrl-C, follows a mood change while it plays, and then prints the normal `goblin status`. Where `goblin status` shows no pixel goblin, or the window is under 9 rows high, or the command is not in the foreground, it prints the normal status once and ends. The motion is small and opt-in; with `NO_COLOR` or plain `goblin status` nothing moves, and a screen reader may re-read the redrawn lines.

## Configuration

File: `${XDG_CONFIG_HOME:-~/.config}/prompt-goblin/config.toml`. Changes take effect from the second prompt after you save.

    idle_minutes = 10        # a decimal such as 0.5 is allowed
    mood_decay_prompts = 3
    commit_aliases = ["gc", "gcm"]
    happy_commands = ["make", "cc", "gcc", "pytest", "norminette"]
    log_commit_messages = true
    events = true            # set false to stop writing the shared log
    color = true
    greet = false            # true: the goblin and its two lines once above the first prompt of a new terminal
    autostart = true         # false: nothing is loaded in a new shell; `goblin start` switches the goblin on in that shell
    redraw = false           # true: zsh moves the pixel goblin above every prompt, gone on Enter; bash draws it after a mood change
    show_exit_badge = true
    garden_glance = true     # false: no log tail read, no window lookups
    plant_side = "right"     # "left" or "right": where the goblin looks when the window position is unknown

Environment: `GOBLIN_PLACEMENT=default|none` (set before the `eval`), `NO_COLOR` turns colour off, `USELESS_FRIENDS_EVENTS` moves the event log.

## Garden glance

When commit-garden (v1.1 or newer) grows or wilts its plant, it writes a `garden` event to the shared log. The next time you run a command, the goblin looks toward the plant for one prompt: happy (`( ^ v ^)`) when it grew, worried (`( o ~ o)`) when it wilted, plain otherwise. The moving pixel goblin (zsh, `redraw = true`) does the same with his eyes and mouth. Then the usual mood comes back. A snort, a sad face or a panic comes first, and the glance waits for the next calm prompt.

- Left or right is worked out from where your terminal window is and where the plant is. When the window position is unknown, the goblin looks to `plant_side` (`"right"` by default).
- Privacy: nothing leaves your machine. Window positions stay in the 0700 state folder, and the only new thing a hook passes to goblin is your terminal device name (for example `/dev/ttys003`), which `ps` already shows.
- Window lookup is local only (`osascript` on macOS, `xdotool` or `xwininfo` on X11). It falls back to `plant_side` on Wayland, WSL, over ssh and inside tmux or screen.
- On macOS, run `goblin doctor` once in a normal terminal window. macOS asks whether the terminal may control itself (Automation); allow it. Until then the goblin uses `plant_side`, and it never shows that dialog from a prompt.
- `goblin doctor` prints three lines (`garden`, `window`, `direction`) that tell you what it found. Set `garden_glance = false` to turn the whole feature off.

## Privacy

- No process ever gets your full command line, because other users on a shared machine can read it. Only the exit code, the first word, the second word (only for `git commit` and `git push`), whether `rm` had both `-r` and `-f`, and the name of your terminal device (`/dev/ttys003`, used to find your window) leave the shell. After a "command not found" (127) not even the words are sent.
- `command` events keep only the first word (`make`, `git`), never arguments, and `null` after exit 127.
- Commit subjects are logged. Set `log_commit_messages = false` to log `null` instead.
- The event log is mode `0600` in a `0700` folder. State and config folders are `0700` too.
- Everything stays on your machine. There is no network code.

## Known gaps

- Commits made in compound commands (`cd x && git commit`) are not seen.
- `git -C dir commit` and git config aliases (`git ci`) are not seen. Use `commit_aliases` for shell aliases.
- Commits made from an IDE are not seen (a per-repo git hook is planned for v1.1).
- bash older than 5 measures command duration with 1 second resolution.
- If you set `TMOUT` after the `eval`, it overrides the goblin's, and the goblin's `TRAPALRM` would swallow your auto-logout. Put the `eval` last.
- zsh: if you set `TMOUT` to exactly the goblin's idle time in seconds and then reload `.zshrc`, the goblin cannot tell it from its own: it takes it over (`goblin doctor` says live sleep is `on`), or, if you also set a `trap ... ALRM`, it drops that `TMOUT`.
- On NFS homes (common at 42), log lines from shells writing at the same moment may rarely interleave. Readers skip malformed lines.
- Commands the shell doesn't know by name (`./a.out`, a typo, a password typed by mistake) are logged with `name: null`. Their exit code still sets the mood.
- The commit event reads the commit hash and message in the background, after your prompt is back. If you move `HEAD` again within a moment (`git commit --amend`, a checkout, the next commit), the event can name that newer commit.
- The garden glance can miss the first garden event when there is no cursor yet and no event log yet (for example with `events = false`).
- `goblin ...` commands never trigger a snort or change the mood by themselves.
- With `ignoreboth` or `ignorespace` in `HISTCONTROL` (bash), running the exact same command twice in a row sends an empty name the second time, because it looks like a command typed with a leading space. The mood still works. When the goblin cannot tell (a `PROMPT_COMMAND` that reloads history, or `HISTCONTROL` switched on after the `eval`), it also sends no name: your privacy wins over the love/snort triggers.
- The goblin never changes `HISTCONTROL`: it turns off the part of bash-preexec that does, so a leading space still keeps a command out of your history. Set `HISTCONTROL` wherever you like.
- bash: if you add to `PROMPT_COMMAND` after the goblin's `eval`, bash-preexec misses the first command you type in that shell (upstream behaviour). Put the `eval "$(goblin init bash)"` line last in `.bashrc`.
- A `PROMPT_COMMAND` or theme that rebuilds `PS1` after the goblin drops the prefix. Use `GOBLIN_PLACEMENT=none`.

## The GIF

`docs/goblin.gif` is made by a script from the web demo; see `docs/README-gif.md`.

## Event contract v1

This section is identical in all three SOWs. Change it in all three at once.

- **Path:** `$USELESS_FRIENDS_EVENTS` if set, else `${XDG_DATA_HOME:-~/.local/share}/useless-friends/events.jsonl`.
- **Permissions:** writers create the folder with mode `0700` and the file with `0600` (commit messages and repo names are private on shared machines).
- **Format:** JSON Lines, UTF-8, one event per line:

```json
{"v":1,"ts":"2026-12-09T21:40:00+01:00","source":"prompt-goblin","event":"commit","data":{"repo":"libft","branch":"main","hash":"3f2a9c1","message":"fix: leak in ft_split"}}
```

| event | data | Writer |
| --- | --- | --- |
| `commit` | `repo`, `branch` (`"HEAD"` when detached), `hash` (short, as `git log --format=%h`), `message` (subject line; `null` when `log_commit_messages = false`) | prompt-goblin |
| `command` | `name` (first word only; `null` when exit is 127), `exit_code`, `duration_ms` | prompt-goblin |
| `mood` | `mood` | prompt-goblin (only when it changes) |
| `norminette` | `ok` (bool), `errors` (int or null; always null in prompt-goblin v1) | prompt-goblin |
| `garden` | `stage`, `health` (0..1) | commit-garden (optional, v1.1) |

- **Writing:** open with `O_APPEND` and write each line in **one** `write()` of under 4 KB, so appends from parallel shells stay whole on local filesystems. Writers truncate `message` so the line fits. Create the folder if it's missing. Appends take no lock.
- **NFS caveat:** `O_APPEND` is not atomic on NFS (common for 42 home folders), so lines may rarely interleave there. Readers must already skip malformed lines; no further guarantee.
- **Size / trim:** when the file passes 1 MB, a writer takes an exclusive `flock` on `events.jsonl.lock` (non-blocking; if it is busy, skip the trim), **re-checks the size under the lock**, copies the last 2,000 lines to a temp file in the same folder, and `os.replace`s it over the log. Lines appended to the old file during the copy may be lost; that is accepted.
- **Reading:**
  - Readers must skip malformed lines, unknown events and unknown fields, and ignore lines whose `v` is greater than they support.
  - Readers that follow the file keep `(inode, offset)`. If the inode changes or the size drops below the offset, the file was trimmed: re-read from the start and de-duplicate by `(ts, source, event, data)`.
  - **The log is a stream, not storage.** `command` events can fill 2,000 lines in about a day, so readers must keep whatever history they need (commit-garden: its own garden state) and must not expect old events to still be there.
- **Clock:** `ts` is local time with offset, ISO 8601, seconds precision (`datetime.now().astimezone().isoformat(timespec="seconds")`).

> The SOW (`00_brief/SOW.md`, section 6) is the source of truth for this contract. If the two ever differ, the SOW wins.
