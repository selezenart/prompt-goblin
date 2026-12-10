"""pty tests for the bash hook, using the stub goblin (never the real CLI)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time

import pytest

from shellpty import HOOKS, Session

BASH = os.environ.get("GOBLIN_TEST_BASH") or shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="bash not installed")


def _bash_version():
    out = subprocess.run([BASH, "-c", 'echo "${BASH_VERSINFO[0]} ${BASH_VERSINFO[1]}"'],
                         capture_output=True, text=True).stdout.split()
    return int(out[0]), int(out[1])


HAS_ARRAY_PC = BASH is not None and _bash_version() >= (5, 1)
# `goblin init bash` makes __bp_adjust_histcontrol a no-op after the vendored text; do the same here.
BP = 'source "%s"\n__bp_adjust_histcontrol() { :; }\n' % (HOOKS / "bash-preexec.sh")


def bsession(tmp_path, pre="", **kw):
    """`pre` goes before bash-preexec (a user PROMPT_COMMAND must exist before it is sourced,
    as the bash-preexec docs require); `rc_before_hook` goes after it."""
    kw["rc_before_hook"] = pre + BP + kw.get("rc_before_hook", "")
    return Session(tmp_path, shell="bash", **kw)


def fake_cmd(tmp_path, name):
    f = tmp_path / "bin" / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("#!/bin/sh\nexit 0\n")
    f.chmod(0o755)


def calls_of(s, kind):
    return [c for c in s.stub_calls() if c.startswith(kind + " ")]


SHOW_PS1 = 'echo "PS1=[${PS1//PGMARK/pg}]"'   # the mark itself would end the pty wait early


def ps1_of(out):
    return re.search(r"PS1=\[(.*)\]", out.split("\n", 1)[1]).group(1)


def test_segment_set_on_first_prompt(tmp_path):
    with bsession(tmp_path, probe=True) as s:
        assert s.stub_calls()[0] == "prompt --shell=bash --no-cmd"
        out = s.run("echo SEG=$GOBLIN_SEGMENT")
        assert "SEG=[G:ok]" in out


def test_false_sends_exit_1_and_user_prompt_command_sees_status(tmp_path):
    with bsession(tmp_path, probe=True) as s:
        s.run("true")   # shellpty's probe is appended after the install string: bash-preexec skips command 1
        s.run("false")
        calls = s.stub_calls()
        assert any(c.startswith("prompt ") and "--exit=1" in c for c in calls)
        assert any(c.startswith("record ") and "--exit=1" in c for c in calls)
        assert s.probe_lines()[-1] == "1 [[G:ok]]"


def test_empty_enter_makes_no_goblin_call(tmp_path):
    with bsession(tmp_path) as s:
        before = s.stub_calls()
        s.enter()
        s.enter()
        assert s.stub_calls() == before


def test_user_prompt_command_string_still_runs(tmp_path):
    rc = 'PROMPT_COMMAND=\'echo UPC >> "%s/u.log"\'\n' % tmp_path
    with bsession(tmp_path, pre=rc) as s:
        s.run("true")
        assert (tmp_path / "u.log").read_text().count("UPC") >= 2
        assert s.stub_calls()


@pytest.mark.skipif(not HAS_ARRAY_PC, reason="array PROMPT_COMMAND needs bash >= 5.1")
def test_user_prompt_command_array_still_runs(tmp_path):
    rc = 'PROMPT_COMMAND=(\'echo UPC1 >> "%s/u.log"\' \'echo UPC2 >> "%s/u.log"\')\n' % (tmp_path, tmp_path)
    with bsession(tmp_path, pre=rc) as s:
        s.run("true")
        text = (tmp_path / "u.log").read_text()
        assert "UPC1" in text and "UPC2" in text
        assert any(c.startswith("record ") for c in s.stub_calls())


def test_user_preexec_still_runs(tmp_path):
    rc = 'myexec() { echo USEREXEC >> "%s/u.log"; }\npreexec_functions+=(myexec)\n' % tmp_path
    with bsession(tmp_path, rc_extra=rc) as s:
        s.run("true")
        assert "USEREXEC" in (tmp_path / "u.log").read_text()
        assert any(c.startswith("record ") for c in s.stub_calls())


def test_users_own_bash_preexec_loaded_first_is_not_resourced(tmp_path):
    # The user's copy is already loaded (with their own preexec); a second source must be a
    # no-op, and our hook must register exactly once on top of it.
    rc = 'myexec() { echo USEREXEC >> "%s/u.log"; }\npreexec_functions+=(myexec)\n' % tmp_path
    again = 'source "%s"\n' % (HOOKS / "bash-preexec.sh")
    with bsession(tmp_path, rc_before_hook=rc + again, rc_extra=again) as s:
        s.run("true")
        assert (tmp_path / "u.log").read_text().count("USEREXEC") == 1
        out = s.run('n=0; for f in "${precmd_functions[@]}"; do [ "$f" = __goblin_precmd ] && n=$((n+1)); done; echo GOB=$n')
        assert "GOB=1" in out
        assert len(calls_of(s, "record")) == 2   # `true` and the check line, once each


def test_hook_sourced_twice_registers_once(tmp_path):
    with bsession(tmp_path, rc_extra='source "%s"\n' % (HOOKS / "bash.sh")) as s:
        s.run("true")
        assert len(calls_of(s, "record")) == 1


def test_ps1_prefix_not_duplicated_with_venv_prefix(tmp_path):
    with bsession(tmp_path, rc_extra='PS1="(venv) $PS1"') as s:
        for _ in range(4):
            s.run("true")
        s.run('PS1="(other) $PS1"')
        s.run("true")
        ps1 = ps1_of(s.run(SHOW_PS1))
        assert ps1.count("[G:ok]") == 1
        assert "(venv)" in ps1 and "(other)" in ps1


def test_placement_none_leaves_ps1(tmp_path):
    with bsession(tmp_path, placement="none") as s:
        s.run("true")
        assert ps1_of(s.run(SHOW_PS1)) == "pg> "


def test_segment_with_pattern_chars_not_duplicated(tmp_path):
    seg = "*?[x]${y} <3"
    with bsession(tmp_path, env_extra={"STUB_SEGMENT": seg}) as s:
        for _ in range(3):
            s.run("true")
        s.run('printf "%%s" "$PS1" > "%s/ps1.out"' % tmp_path)
        assert (tmp_path / "ps1.out").read_text().count("<3") == 1


def test_no_done_or_job_lines(tmp_path):
    with bsession(tmp_path) as s:
        text = "\n".join(s.run(c) for c in ("true", "false", "echo hi", "true"))
        assert "Done" not in text
        assert not re.search(r"^\[\d+\]", text.replace("\r", ""), re.M)


def test_argv_privacy(tmp_path):
    with bsession(tmp_path) as s:
        s.run("echo s3cr3t-arg && false")
        s.run("export TOKEN=s3cr3t-tok")
        log = "\n".join(s.stub_calls())
        assert "s3cr3t" not in log
        assert "--w1=echo" in log


def test_missing_goblin_defines_nothing(tmp_path):
    with bsession(tmp_path, with_stub=False) as s:
        out = s.run("echo F=$(type -t __goblin_precmd) H=${GOBLIN_HOOK:-unset}")
        assert "F= " in out and "H=unset" in out


def test_without_bash_preexec_defines_nothing(tmp_path):
    with Session(tmp_path, shell="bash") as s:
        out = s.run("echo F=$(type -t __goblin_precmd) H=${GOBLIN_HOOK:-unset}")
        assert "F= " in out and "H=unset" in out


def test_segment_plain_exported_to_children(tmp_path):
    with bsession(tmp_path) as s:
        out = s.run("env | grep '^GOBLIN_SEGMENT_PLAIN='")
        assert "GOBLIN_SEGMENT_PLAIN=(o_o)" in out


def test_exit_127_sends_empty_words(tmp_path):
    with bsession(tmp_path) as s:
        s.run("hunter2xyz")
        calls = s.stub_calls()
        assert "hunter2xyz" not in "\n".join(calls)
        rec = [c for c in calls if c.startswith("record ")][-1]
        pr = [c for c in calls if c.startswith("prompt ") and "--exit=127" in c][-1]
        for c in (rec, pr):
            assert "--w1= " in c + " " and "--w2=" in c
            assert "--w1=hunter" not in c


def test_rmrf_flag_passed(tmp_path):
    with bsession(tmp_path) as s:
        s.run("rm -rf %s/nonexistent-goblin-test-dir" % tmp_path)
        assert any(c.startswith("prompt ") and "--rmrf" in c for c in s.stub_calls())


def last_idle(s):
    pr = [c for c in s.stub_calls() if c.startswith("prompt ") and "--exit=0" in c][-1]
    return int(re.search(r"--idle-s=(\d+)", pr).group(1))


def test_idle_is_at_least_the_gap(tmp_path):
    with bsession(tmp_path, idle_s=1) as s:
        time.sleep(3.2)
        s.run("true")
        assert last_idle(s) >= 3


def test_empty_enter_resets_idle_clock(tmp_path):
    with bsession(tmp_path, idle_s=1) as s:
        time.sleep(3.2)
        s.enter()
        s.run("true")
        assert last_idle(s) < 3


def test_time_inside_a_command_does_not_count_as_idle(tmp_path):
    with bsession(tmp_path) as s:
        s.run("sleep 2")
        s.run("true")
        assert last_idle(s) < 2


@pytest.mark.parametrize("word", ["hunter2*", "pa?ss", "pw[1]x", "=secret", "hunter2xyz"])
def test_unknown_word_sends_no_w1(tmp_path, word):
    with bsession(tmp_path) as s:
        s.run(word)
        calls = s.stub_calls()
        log = "\n".join(calls)
        assert "hunter2" not in log and "secret" not in log and "pa?ss" not in log and "pw[1]x" not in log
        rec = [c for c in calls if c.startswith("record ")][-1]
        assert "--w1= " in rec + " " and "--w2=" in rec


def test_known_words_still_sent(tmp_path):
    fake_cmd(tmp_path, "make")
    fake_cmd(tmp_path, "git")
    rc = "alias gg='true'\nmyfn() { true; }\n"
    with bsession(tmp_path, rc_extra=rc) as s:
        for line in ("make", "gg", "myfn", "echo hi", "git commit -m x"):
            s.run(line)
        log = "\n".join(s.stub_calls()) + " "
        for w in ("make", "gg", "myfn", "echo"):
            assert "--w1=%s " % w in log
        assert "--w1=git --w2=commit" in log


HOSTILE = "set -u\nshopt -s nocasematch nullglob\nset -f\n"


def test_hostile_options_keep_words_and_secret_out_of_argv(tmp_path):
    fake_cmd(tmp_path, "mysql")
    with bsession(tmp_path, rc_before_hook=HOSTILE) as s:
        s.run("mysql -pS3cret db")
        s.run("true")
        calls = s.stub_calls()
        assert "S3cret" not in "\n".join(calls)
        assert any(c.startswith("record ") and "--w1=mysql " in c + " " for c in calls)


def test_hostile_options_rmrf_and_127(tmp_path):
    with bsession(tmp_path, rc_before_hook=HOSTILE) as s:
        s.run("rm -rf %s/nope" % tmp_path)
        s.run("hunter2xyz")
        calls = s.stub_calls()
        assert any(c.startswith("prompt ") and "--rmrf" in c for c in calls)
        assert "hunter2xyz" not in "\n".join(calls)


def test_hook_does_not_change_shell_options(tmp_path):
    with bsession(tmp_path, hook=False) as s:
        s.run("true")
        before = s.run("set +o; shopt -p")
    with bsession(tmp_path, hook=True) as s:
        s.run("true")
        after = s.run("set +o; shopt -p")
    norm = lambda t: sorted(l for l in t.replace("\r", "").splitlines() if l.startswith(("set ", "shopt ")))
    assert norm(before) == norm(after)


# ---- HISTCONTROL privacy (bash-preexec's adjust function is a no-op, so HISTCONTROL is never touched) ----

@pytest.mark.parametrize("hc", ["ignoreboth", "ignorespace", "ignorespace:erasedups", "ignoredups", ""])
def test_histcontrol_unchanged_after_hook_loads(tmp_path, hc):
    with bsession(tmp_path, rc_before_hook="HISTCONTROL=%s\n" % hc) as s:
        assert "HC=[%s]" % hc in s.run("echo HC=[$HISTCONTROL]")
        s.run("true")
        assert "HC=[%s]" % hc in s.run("echo HC=[$HISTCONTROL]")


def test_histcontrol_unset_stays_unset(tmp_path):
    with bsession(tmp_path, rc_before_hook="unset HISTCONTROL\n") as s:
        assert "HC=unset" in s.run("echo HC=${HISTCONTROL-unset}")


def _hist_rc(tmp_path):
    hist = tmp_path / "hist"
    hist.write_text("make\n")
    return "HISTFILE=%s\nHISTCONTROL=ignoreboth\nhistory -r\n" % hist


def test_leading_space_command_never_leaks_into_argv(tmp_path):
    fake_cmd(tmp_path, "make")
    with bsession(tmp_path, rc_before_hook=_hist_rc(tmp_path)) as s:
        s.run("make")
        s.run(" echo LEAK-s3cretword --token=LEAK-tok")
        s.run(" export API_KEY=LEAK-key")
        assert "LEAK" not in "\n".join(s.stub_calls())


def test_leading_space_command_does_not_reuse_previous_words(tmp_path):
    fake_cmd(tmp_path, "make")
    fake_cmd(tmp_path, "git")
    with bsession(tmp_path, rc_before_hook=_hist_rc(tmp_path)) as s:
        s.run("make")
        s.run("git commit -m one")
        s.run(" true")
        s.run(" false")
        recs = calls_of(s, "record")
        prs = [c for c in calls_of(s, "prompt") if "--exit=" in c]
        for c in (recs[-1], recs[-2], prs[-1], prs[-2]):
            assert "--w1= " in c + " " and "--w2= " in c + " ", c
        assert "--w1=git --w2=commit" in "\n".join(recs)
        s.run("make")
        assert "--w1=make " in calls_of(s, "record")[-1] + " "


def test_leading_space_first_command_with_loaded_history(tmp_path):
    fake_cmd(tmp_path, "make")
    with bsession(tmp_path, rc_before_hook=_hist_rc(tmp_path)) as s:
        s.run(" echo LEAK-first")
        calls = s.stub_calls()
        assert "LEAK" not in "\n".join(calls)
        assert not any("--w1=make" in c for c in calls_of(s, "record"))


def test_leading_space_first_command_with_empty_history(tmp_path):
    with bsession(tmp_path, rc_before_hook="HISTCONTROL=ignoreboth\n") as s:
        s.run(" echo LEAK-first")
        s.run("true")
        assert "LEAK" not in "\n".join(s.stub_calls())


def test_without_ignorespace_leading_space_commands_keep_words(tmp_path):
    fake_cmd(tmp_path, "git")
    with bsession(tmp_path, rc_before_hook="HISTCONTROL=ignoredups\n") as s:
        s.run(" git commit -m x")
        assert "--w1=git --w2=commit" in "\n".join(calls_of(s, "record"))


# ---- review round 5: erasedups, history-reloading PROMPT_COMMAND, REPLY ----

def test_erasedups_repeat_of_older_command_keeps_words(tmp_path):
    fake_cmd(tmp_path, "git")
    fake_cmd(tmp_path, "make")
    with bsession(tmp_path, rc_before_hook="HISTCONTROL=ignoreboth:erasedups\n") as s:
        s.run("true")
        s.run("git commit -m one")
        s.run("make")
        s.run("git commit -m one")      # erased from the old position: same history number as `make`
        recs = calls_of(s, "record")
        assert "--w1=git --w2=commit" in recs[-1], recs
        assert "--w1=make" in recs[-2], recs


def test_erasedups_leading_space_still_sends_empty_words(tmp_path):
    fake_cmd(tmp_path, "make")
    with bsession(tmp_path, rc_before_hook="HISTCONTROL=ignoreboth:erasedups\n") as s:
        s.run("true")
        s.run("make")
        s.run(" echo LEAK-x")
        recs = calls_of(s, "record")
        assert "--w1= " in recs[-1] + " " and "LEAK" not in "\n".join(s.stub_calls()), recs


def test_history_reloading_prompt_command_does_not_give_wrong_words(tmp_path):
    fake_cmd(tmp_path, "git")
    other = tmp_path / "other"
    other.write_text("git push\n")
    pre = 'PROMPT_COMMAND=\'history -r "%s"\'\n' % other
    with bsession(tmp_path, pre=pre, rc_before_hook="HISTCONTROL=ignoreboth\n") as s:
        s.run("true")
        s.run(" echo LEAK-secret")
        s.run(" true")
        calls = s.stub_calls()
        assert "LEAK" not in "\n".join(calls)
        for c in (calls_of(s, "record")[-1], calls_of(s, "record")[-2]):
            assert "--w1= " in c + " " and "--w2= " in c + " ", c
        assert not any("--w2=push" in c for c in calls)


def test_user_reply_variable_survives_prompts(tmp_path):
    with bsession(tmp_path, rc_before_hook="REPLY=userval\n") as s:
        s.run("true")
        s.run("false")
        assert "R=[userval]" in s.run("echo R=[$REPLY]")
