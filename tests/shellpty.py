"""pexpect helper: an isolated interactive zsh/bash with a stub goblin on PATH.

Nothing here reads or writes the real home: HOME, ZDOTDIR and XDG_* point at a
temp dir, and zsh runs with -f-like isolation (our own .zshrc only).
"""
from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path

import pexpect

HERE = Path(__file__).resolve().parent
HOOKS = HERE.parent / "src" / "prompt_goblin" / "hooks"
STUB = HERE / "stub_goblin.sh"
MARK = "PGMARK> "


def install_stub(bindir: Path) -> Path:
    bindir.mkdir(parents=True, exist_ok=True)
    dst = bindir / "goblin"
    shutil.copy(STUB, dst)
    dst.chmod(dst.stat().st_mode | stat.S_IXUSR)
    return dst


def base_env(tmp: Path, with_stub: bool = True) -> dict:
    home = tmp / "home"
    home.mkdir(parents=True, exist_ok=True)
    bindir = tmp / "bin"
    if with_stub:
        install_stub(bindir)
    else:
        bindir.mkdir(parents=True, exist_ok=True)
    path = ":".join(([str(bindir)] if with_stub else []) + ["/usr/bin", "/bin", "/usr/sbin", "/sbin"])
    env = {
        "HOME": str(home),
        "PATH": path,
        "TERM": "dumb",
        "LANG": "en_US.UTF-8",
        "XDG_STATE_HOME": str(tmp / "state"),
        "XDG_CONFIG_HOME": str(tmp / "config"),
        "XDG_DATA_HOME": str(tmp / "data"),
        "USELESS_FRIENDS_EVENTS": str(tmp / "events.jsonl"),
        "STUB_LOG": str(tmp / "stub.log"),
        # git must never walk up from the temp dir into a real repo
        "GIT_CEILING_DIRECTORIES": str(tmp),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    }
    return env


class Session:
    """An interactive shell. Use as a context manager."""

    def __init__(self, tmp, shell="zsh", rc_extra="", hook=True, probe=False,
                 placement="default", idle_s=300, with_stub=True, env_extra=None,
                 rc_before_hook="", timeout=15):
        self.tmp = Path(tmp)
        self.shell = shell
        self.log = self.tmp / "stub.log"
        self.probe_file = self.tmp / "probe.log"
        self.timeout = timeout
        env = base_env(self.tmp, with_stub)
        env.update(env_extra or {})
        script = HOOKS / ("zsh.sh" if shell == "zsh" else "bash.sh")
        lines = []
        if shell == "zsh":
            lines.append("PS1='%s'" % MARK)
            lines.append("PROMPT_EOL_MARK=''")
        else:
            lines.append("PS1='%s'" % MARK)
        lines.append(rc_before_hook)
        if hook:
            lines.append("__GOBLIN_IDLE_S=%d" % idle_s)
            lines.append("__GOBLIN_PLACEMENT=%s" % placement)
            lines.append('source "%s"' % script)
        if probe:
            if shell == "zsh":
                lines.append('__probe() { print -r -- "$? [$GOBLIN_SEGMENT]" >> "%s"; }' % self.probe_file)
                lines.append("autoload -Uz add-zsh-hook; add-zsh-hook precmd __probe")
            else:
                lines.append('PROMPT_COMMAND="${PROMPT_COMMAND:+$PROMPT_COMMAND;}"\'echo "$? [$GOBLIN_SEGMENT]" >> "%s"\'' % self.probe_file)
        lines.append(rc_extra)
        rc = "\n".join(lines) + "\n"
        if shell == "zsh":
            zd = self.tmp / "zdot"
            zd.mkdir(parents=True, exist_ok=True)
            (zd / ".zshrc").write_text(rc)
            env["ZDOTDIR"] = str(zd)
            argv = ["-i"]
            cmd = shutil.which("zsh")
            # no global rc files: -d skips /etc/zshrc etc.
            argv = ["-d", "-i"]
        else:
            rcf = self.tmp / "bashrc"
            rcf.write_text(rc)
            cmd = os.environ.get("GOBLIN_TEST_BASH") or shutil.which("bash")
            argv = ["--noprofile", "--rcfile", str(rcf), "-i"]
        workdir = self.tmp / "work"
        workdir.mkdir(parents=True, exist_ok=True)
        self.child = pexpect.spawn(cmd, argv, env=env, cwd=str(workdir), encoding="utf-8",
                                   timeout=timeout, dimensions=(24, 200))
        self.child.delaybeforesend = 0.02
        self.wait_prompt()

    def wait_prompt(self):
        self.child.expect_exact(MARK)
        return self.child.before

    def run(self, line):
        """Send one line, wait for the next prompt, return the output in between."""
        self.child.sendline(line)
        return self.wait_prompt()

    def enter(self):
        self.child.send("\r")
        return self.wait_prompt()

    def stub_calls(self):
        import time
        time.sleep(0.3)  # record runs in the background
        if not self.log.exists():
            return []
        return self.log.read_text().splitlines()

    def probe_lines(self):
        if not self.probe_file.exists():
            return []
        return self.probe_file.read_text().splitlines()

    def close(self):
        try:
            self.child.sendline("exit")
            self.child.expect(pexpect.EOF, timeout=3)
        except Exception:
            pass
        self.child.close(force=True)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
