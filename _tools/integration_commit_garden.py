#!/usr/bin/env python3
"""Integration test: prompt-goblin (writer) -> shared event log -> commit-garden (reader).

Run:  .venv/bin/python -B _tools/integration_commit_garden.py [--garden DIR]
commit-garden location: --garden, else env COMMIT_GARDEN_DIR, else <repo>/../commit-garden.
Its python is <garden>/.venv/bin/python (must exist).
Everything happens in a temp dir (fake HOME/XDG, GIT_CEILING_DIRECTORIES), always removed at the end.
commit-garden is only imported (read-only, no bytecode written there).
Result: 04_test/output/integration-commit-garden.md
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time, traceback
from datetime import datetime

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
GOBLIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
_ap.add_argument("--garden", help="commit-garden checkout (default: $COMMIT_GARDEN_DIR or <repo>/../commit-garden)")
GARDEN = os.path.abspath(_ap.parse_args().garden or os.environ.get("COMMIT_GARDEN_DIR")
                         or os.path.join(os.path.dirname(GOBLIN), "commit-garden"))
GARDEN_PY = os.path.join(GARDEN, ".venv", "bin", "python")
for _what, _p in (("commit-garden source", os.path.join(GARDEN, "src", "commit_garden")),
                  ("commit-garden python", GARDEN_PY)):
    if not os.path.exists(_p):
        sys.exit("error: %s not found at %s\n(use --garden DIR or COMMIT_GARDEN_DIR; expected <garden>/src/commit_garden and <garden>/.venv/bin/python)" % (_what, _p))
OUT = os.path.join(GOBLIN, "04_test", "output", "integration-commit-garden.md")
GOBLIN_BIN = os.path.join(GOBLIN, ".venv", "bin", "goblin")
sys.path.insert(0, os.path.join(GARDEN, "src"))
sys.path.insert(0, os.path.join(GOBLIN, "src"))

TMP = tempfile.mkdtemp(prefix="goblin-garden-it-")
try:
    HOME = os.path.join(TMP, "home")
    os.makedirs(HOME)
    BASE_ENV = {
        "PATH": os.environ.get("PATH", ""), "HOME": HOME,
        "XDG_DATA_HOME": os.path.join(TMP, "xdg-data"), "XDG_CONFIG_HOME": os.path.join(TMP, "xdg-config"),
        "XDG_STATE_HOME": os.path.join(TMP, "xdg-state"), "XDG_CACHE_HOME": os.path.join(TMP, "xdg-cache"),
        "GIT_CEILING_DIRECTORIES": TMP, "GIT_CONFIG_GLOBAL": os.path.join(TMP, "gitconfig"),
        "GIT_CONFIG_NOSYSTEM": "1", "PYTHONDONTWRITEBYTECODE": "1", "TZ": "Europe/Paris",
        "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }
    for k, v in BASE_ENV.items():
        if k not in ("PATH",):
            os.environ[k] = v
    os.environ.pop("USELESS_FRIENDS_EVENTS", None)
    LOG = os.path.join(BASE_ENV["XDG_DATA_HOME"], "useless-friends", "events.jsonl")
    REPO = os.path.join(TMP, "work", "demo-repo")
    os.makedirs(REPO)

    from commit_garden import paths as gpaths
    from commit_garden.sources import events as gev
    from commit_garden.core import LogCursor, GardenState
    from commit_garden import model as gmodel
    from prompt_goblin import events as wev

    RESULTS = []  # (n, title, ok, notes)


    def run(args, cwd=REPO, env=None, check=False):
        e = dict(BASE_ENV)
        e.update(env or {})
        return subprocess.run(args, cwd=cwd, env=e, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)


    def git(*a, **kw):
        return run(["git"] + list(a), **kw)


    def goblin(*a, env=None):
        return run([GOBLIN_BIN] + list(a), env=env)


    def short_head():
        return git("rev-parse", "--short", "HEAD").stdout.decode().strip()


    def commit(msg, fname=None):
        n = fname or "f%d.txt" % time.time_ns()
        with open(os.path.join(REPO, n), "w") as f:
            f.write(msg)
        git("add", n)
        r = git("commit", "-q", "-m", msg)
        assert r.returncode == 0, r.stderr
        return short_head()


    def raw_lines(path=LOG):
        with open(path, "rb") as f:
            return [l for l in f.read().split(b"\n") if l]


    def check(n, title):
        def deco(fn):
            notes = []
            try:
                ok = fn(notes)
            except Exception:
                ok = False
                notes.append("EXCEPTION: " + traceback.format_exc().strip().splitlines()[-1])
            RESULTS.append((n, title, bool(ok), notes))
            return fn
        return deco


    def _read_text(path):
        with open(path, encoding="utf-8") as f:
            return f.read()


    def reset_log():
        shutil.rmtree(os.path.dirname(LOG), ignore_errors=True)


    NOW = datetime.now().astimezone()

    git("init", "-q", "-b", "main")
    git("config", "commit.gpgsign", "false")

    # ---------------------------------------------------------------- 1
    @check(1, "Path agreement")
    def _(notes):
        ok = True
        home = HOME
        cases = []
        base = {"HOME": home}
        for label, extra in [("XDG unset", {}), ("XDG set", {"XDG_DATA_HOME": os.path.join(TMP, "x2")}),
                             ("XDG empty", {"XDG_DATA_HOME": ""}),
                             ("override", {"XDG_DATA_HOME": os.path.join(TMP, "x2"), "USELESS_FRIENDS_EVENTS": os.path.join(TMP, "o", "e.jsonl")}),
                             ("override empty", {"USELESS_FRIENDS_EVENTS": ""})]:
            env = dict(base); env.update(extra)
            g = str(gpaths.default_events_path(env=env, home=home))
            code = ("import os,sys;sys.path.insert(0,%r);from prompt_goblin import events;print(events.events_path())" % os.path.join(GOBLIN, "src"))
            e = {k: v for k, v in BASE_ENV.items() if k not in ("XDG_DATA_HOME",)}
            e.update(env)
            e["HOME"] = home
            w = subprocess.run([sys.executable, "-B", "-c", code], env=e, capture_output=True).stdout.decode().strip()
            same = (g == w)
            ok &= same
            notes.append("%s: garden=%s writer=%s %s" % (label, g.replace(TMP, "$TMP"), w.replace(TMP, "$TMP"), "OK" if same else "MISMATCH"))
        return ok

    # ---------------------------------------------------------------- 2
    @check(2, "Real commits, command/mood events parsed, short hash/message/repo/day")
    def _(notes):
        reset_log()
        ok = True
        expected = []
        for i, msg in enumerate(["feat: first", "fix: second (ünï)", "chore: third"]):
            h = commit(msg)
            r = goblin("record", "--exit=0", "--w1=git", "--w2=commit")
            expected.append((h, msg))
            if r.returncode != 0 or r.stdout or r.stderr:
                ok = False; notes.append("record not silent/rc=%s" % r.returncode)
        goblin("record", "--exit=1", "--w1=make", "--w2=")            # failing command
        goblin("record", "--exit=127", "--w1=nosuch", "--w2=")
        p = goblin("prompt", "--shell=zsh", "--exit=1")
        goblin("pet")
        lines = raw_lines()
        reader = gev.EventLogReader(gpaths.default_events_path(env=os.environ, home=HOME))
        evs = reader.poll()
        kinds = [e.event for e in evs]
        notes.append("lines=%d garden-parsed(commit+mood only)=%d kinds=%s" % (len(lines), len(evs), {k: kinds.count(k) for k in set(kinds)}))
        # every line must be valid JSON, v=1, perms
        for l in lines:
            o = json.loads(l.decode("utf-8"))
            assert o["v"] == 1 and o["source"] == "prompt-goblin"
        parsed_events = {json.loads(l)["event"] for l in lines}
        # garden is allowed to drop command/norminette; every commit/mood line must be parsed
        want = sum(1 for l in lines if json.loads(l)["event"] in ("commit", "mood"))
        if want != len(evs):
            ok = False; notes.append("garden parsed %d of %d commit/mood lines" % (len(evs), want))
        commits = [gev.to_commit(e, NOW) for e in evs if e.event == "commit"]
        if len(commits) != 3 or any(c is None for c in commits):
            return False
        for c, (h, msg) in zip(commits, expected):
            good = c.hash == h and c.message == msg and c.repo == "demo-repo" and c.day == datetime.now().date()
            ok &= good
            notes.append("commit %s msg=%r repo=%s day=%s %s" % (c.hash, c.message, c.repo, c.day, "OK" if good else "BAD (want %s %r)" % (h, msg)))
        moods = [e.data.get("mood") for e in evs if e.event == "mood"]
        notes.append("mood events seen by garden: %s" % moods)
        if not moods:
            ok = False; notes.append("no mood event produced by prompt(exit=1)/pet")
        nm = [json.loads(l)["data"] for l in lines if json.loads(l)["event"] == "command"]
        notes.append("command events written: %d (garden ignores them, by design)" % len(nm))
        mode = oct(os.stat(LOG).st_mode & 0o777), oct(os.stat(os.path.dirname(LOG)).st_mode & 0o777)
        notes.append("perms file/dir = %s" % (mode,))
        ok &= mode == ("0o600", "0o700")
        return ok

    # ---------------------------------------------------------------- 3
    @check(3, "Tailing + restart with saved cursor: only new events, none lost/doubled")
    def _(notes):
        reset_log()
        path = gpaths.default_events_path(env=os.environ, home=HOME)
        r1 = gev.EventLogReader(path)
        assert r1.poll() == [] and not r1.exists
        seen = []
        hs = []
        for i in range(3):
            hs.append(commit("t3 a%d" % i)); goblin("record", "--exit=0", "--w1=git", "--w2=commit")
        a = r1.poll(); seen += [e.data["hash"] for e in a if e.event == "commit"]
        cur = r1.cursor
        for i in range(2):
            hs.append(commit("t3 b%d" % i)); goblin("record", "--exit=0", "--w1=git", "--w2=commit")
        r2 = gev.EventLogReader(path, LogCursor(path=cur.path, offset=cur.offset, inode=cur.inode))  # "restart"
        b = r2.poll(); seen += [e.data["hash"] for e in b if e.event == "commit"]
        again = r2.poll()
        notes.append("poll1=%d, after restart=%d, extra poll=%d, hashes=%s" % (len(a), len(b), len(again), seen))
        return seen == hs and not again and len(b) == 2

    # ---------------------------------------------------------------- 4
    @check(4, "log_commit_messages=false -> message null, garden handles it")
    def _(notes):
        reset_log()
        cfgdir = os.path.join(BASE_ENV["XDG_CONFIG_HOME"], "prompt-goblin")
        os.makedirs(cfgdir, exist_ok=True)
        with open(os.path.join(cfgdir, "config.toml"), "w") as f:
            f.write("log_commit_messages = false\n")
        h = commit("secret subject")
        goblin("record", "--exit=0", "--w1=git", "--w2=commit")
        lines = [json.loads(l) for l in raw_lines() if b'"commit"' in l]
        msg_null = lines and lines[-1]["data"]["message"] is None and "secret subject" not in _read_text(LOG)
        ev = gev.EventLogReader(LOG).poll()
        c = [gev.to_commit(e, NOW) for e in ev if e.event == "commit"]
        notes.append("data=%s; garden CommitEvent=%s" % (lines[-1]["data"] if lines else None, c))
        os.remove(os.path.join(cfgdir, "config.toml"))
        goblin("status")  # refresh cache
        return bool(msg_null) and len(c) == 1 and c[0] and c[0].hash == h and c[0].message == ""

    # ---------------------------------------------------------------- 5
    @check(5, "Long/unicode commit message cut to <4096 bytes, valid UTF-8, garden parses")
    def _(notes):
        reset_log()
        subject = "feat: " + ("\U0001F600é漢" * 700)
        subject_b = len(subject.encode())
        h = commit(subject)
        goblin("record", "--exit=0", "--w1=git", "--w2=commit")
        lines = raw_lines()
        cl = [l for l in lines if b'"event":"commit"' in l]
        if not cl:
            notes.append("NO commit line written for long message"); return False
        l = cl[-1]
        l.decode("utf-8")
        full = l + b"\n"
        ev = gev.EventLogReader(LOG).poll()
        c = [gev.to_commit(e, NOW) for e in ev if e.event == "commit"]
        m = c[0].message if c else None
        notes.append("subject=%d bytes, line=%d bytes (+nl=%d), garden msg=%d bytes, hash %s" % (subject_b, len(l), len(full), len(m.encode()) if m else -1, c[0].hash if c else None))
        return len(full) <= 4095 and bool(c) and c[0].hash == h and subject.startswith(m) and len(m) > 100 and "�" not in m

    # ---------------------------------------------------------------- 6
    @check(6, "Trim (new inode): garden re-reads, model counts no commit twice")
    def _(notes):
        reset_log()
        wev.TRIM_AT_BYTES = 30_000   # shrink in-process; real values: 1 MiB / 2000 lines
        wev.KEEP_LINES = 60
        st = GardenState()
        reader = gev.EventLogReader(LOG)
        today = datetime.now().date()
        allh = []
        counted = 0
        inodes = []
        trimmed_times = 0
        for i in range(400):
            h = "%07x" % (0xabc0000 + i)
            allh.append(h)
            wev.append_event("commit", {"repo": "r", "branch": "main", "hash": h, "message": "m%d" % i}, LOG)
            wev.append_event("command", {"name": "make", "exit_code": 0, "duration_ms": 1}, LOG)
            before = os.stat(LOG).st_ino
            if wev.maybe_trim(LOG):
                trimmed_times += 1
                inodes.append((before, os.stat(LOG).st_ino))
            if i % 7 == 0:   # garden polls irregularly
                for e in reader.poll():
                    c = gev.to_commit(e, NOW)
                    if c:
                        st, new = gmodel.apply_commit(st, c); counted += new
        for e in reader.poll():
            c = gev.to_commit(e, NOW)
            if c:
                st, new = gmodel.apply_commit(st, c); counted += new
        lost = 400 - st.commits
        notes.append("trims=%d (inode changes %s), commits counted=%d of 400, new-flags=%d, sum(day_counts)=%d" % (
            trimmed_times, all(a != b for a, b in inodes), st.commits, counted, sum(st.day_counts.values())))
        # force a guaranteed re-read of trimmed file from a stale cursor, then re-feed everything: must be 0 new
        stale = gev.EventLogReader(LOG, LogCursor(path=str(LOG), offset=10**9, inode=1))
        dup = 0
        for e in stale.poll():
            c = gev.to_commit(e, NOW)
            if c:
                st, new = gmodel.apply_commit(st, c); dup += new
        notes.append("re-read from stale cursor added %d new (must be 0); commits lost to trim between polls=%d (accepted by contract if polled rarely)" % (dup, lost))
        return trimmed_times > 0 and dup == 0 and st.commits == counted and st.commits <= 400 and st.commits >= 100

    # ---------------------------------------------------------------- 7
    @check(7, "Concurrency: writer process appends 200 commits while garden polls")
    def _(notes):
        reset_log()
        code = ("import sys;sys.path.insert(0,%r);from prompt_goblin import events as e\n"
                "for i in range(200):\n e.append_event('commit',{'repo':'r','branch':'main','hash':'%%07x'%%(0xdead000+i),'message':'m %%d'%%i})\n"
                "print('done')\n") % os.path.join(GOBLIN, "src")
        env = dict(BASE_ENV)
        env["PYTHONPATH"] = os.path.join(GOBLIN, "src")
        # two writers x 100 would be a stronger test: use 2 procs, 100 each, disjoint hashes
        codes = [code.replace("range(200)", "range(%d,%d)" % (a, b)) for a, b in ((0, 100), (100, 200))]
        procs = [subprocess.Popen([sys.executable, "-B", "-c", c], env=env, stdout=subprocess.DEVNULL) for c in codes]
        reader = gev.EventLogReader(LOG)
        got = []; polls = 0
        deadline = time.monotonic() + 60
        while any(p.poll() is None for p in procs) and time.monotonic() < deadline:
            got += reader.poll(); polls += 1
        for p in procs:
            try:
                p.wait(timeout=max(1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                p.kill(); p.wait()
        got += reader.poll(); polls += 1
        hs = [e.data["hash"] for e in got if e.event == "commit"]
        nlines = len(raw_lines())
        notes.append("polls=%d lines=%d parsed=%d distinct=%d dup=%d" % (polls, nlines, len(hs), len(set(hs)), len(hs) - len(set(hs))))
        return nlines == 200 and len(hs) == 200 and len(set(hs)) == 200 and all(p.returncode == 0 for p in procs)

    # ---------------------------------------------------------------- 8
    @check(8, "Contract text diff between the two SOWs")
    def _(notes):
        def section(path, start_re):
            with open(path, encoding="utf-8") as f:
                txt = f.read()
            m = re.search(start_re, txt, re.M)
            rest = txt[m.end():]
            n = re.search(r"^#{2,3} ", rest, re.M)
            return rest[: n.start()] if n else rest
        a = section(os.path.join(GOBLIN, "00_brief", "SOW.md"), r"^## 6\. Shared event log.*$")
        b = section(os.path.join(GARDEN, "00_brief", "SOW.md"), r"^### Shared event log.*$")
        def bullets(t):
            out = {}
            for m in re.finditer(r"^- \*\*([^*]+?):?\*\*:?\s*(.*)$", t, re.M):
                out[m.group(1).strip(": ")] = m.group(2).strip()
            return out
        ba, bb = bullets(a), bullets(b)
        diffs = []
        for k in sorted(set(ba) | set(bb)):
            if k not in bb: diffs.append("garden SOW lacks rule '%s'" % k)
            elif k not in ba: diffs.append("goblin SOW lacks rule '%s'" % k)
            elif ba[k] != bb[k]: diffs.append("rule '%s' differs" % k)
        def table(t):
            return {r.split("|")[1].strip(): r.split("|")[2].strip() for r in t.splitlines() if r.startswith("| `")}
        ta, tb = table(a), table(b)
        for k in sorted(set(ta) | set(tb)):
            if ta.get(k) != tb.get(k): diffs.append("event %s data: goblin=%r garden=%r" % (k, ta.get(k), tb.get(k)))
        ja = re.findall(r"```json\n(.*?)\n```", a, re.S); jb = re.findall(r"```json\n(.*?)\n```", b, re.S)
        if ja != jb: diffs.append("example JSON differs")
        notes.extend(diffs or ["identical"])
        notes.append("(SOW text claims 'identical in all three SOWs'; any diff above breaks that claim)")
        return not diffs

    # ---------------------------------------------------------------- report
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    allok = all(r[2] for r in RESULTS)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("# Integration: prompt-goblin -> event log -> commit-garden\n\nGenerated %s. Verdict: **%s** (%d/%d)\n\n" % (
            datetime.now().isoformat(timespec="seconds"), "PASS" if allok else "FAIL", sum(r[2] for r in RESULTS), len(RESULTS)))
        f.write("| # | check | result |\n|---|---|---|\n")
        for n, t, ok, _n in RESULTS:
            f.write("| %d | %s | %s |\n" % (n, t, "PASS" if ok else "FAIL"))
        f.write("\n## Details\n")
        for n, t, ok, notes in RESULTS:
            f.write("\n### %d. %s - %s\n" % (n, t, "PASS" if ok else "FAIL"))
            for x in notes:
                f.write("- %s\n" % x.replace(TMP, "$TMP"))
    for n, t, ok, notes in RESULTS:
        print(n, "PASS" if ok else "FAIL", t)
    print("report:", os.path.relpath(OUT, GOBLIN))
    sys.exit(0 if allok else 1)
finally:
    shutil.rmtree(TMP, ignore_errors=True)
