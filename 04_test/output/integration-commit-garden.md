# Integration: prompt-goblin -> event log -> commit-garden

Generated 2026-12-11T06:50:40. Verdict: **FAIL** (7/8)

| # | check | result |
|---|---|---|
| 1 | Path agreement | PASS |
| 2 | Real commits, command/mood events parsed, short hash/message/repo/day | PASS |
| 3 | Tailing + restart with saved cursor: only new events, none lost/doubled | PASS |
| 4 | log_commit_messages=false -> message null, garden handles it | PASS |
| 5 | Long/unicode commit message cut to <4096 bytes, valid UTF-8, garden parses | PASS |
| 6 | Trim (new inode): garden re-reads, model counts no commit twice | PASS |
| 7 | Concurrency: writer process appends 200 commits while garden polls | PASS |
| 8 | Contract text diff between the two SOWs | FAIL |

## Details

### 1. Path agreement - PASS
- XDG unset: garden=$TMP/home/.local/share/useless-friends/events.jsonl writer=$TMP/home/.local/share/useless-friends/events.jsonl OK
- XDG set: garden=$TMP/x2/useless-friends/events.jsonl writer=$TMP/x2/useless-friends/events.jsonl OK
- XDG empty: garden=$TMP/home/.local/share/useless-friends/events.jsonl writer=$TMP/home/.local/share/useless-friends/events.jsonl OK
- override: garden=$TMP/o/e.jsonl writer=$TMP/o/e.jsonl OK
- override empty: garden=$TMP/home/.local/share/useless-friends/events.jsonl writer=$TMP/home/.local/share/useless-friends/events.jsonl OK

### 2. Real commits, command/mood events parsed, short hash/message/repo/day - PASS
- lines=10 garden-parsed(commit+mood only)=5 kinds={'commit': 3, 'mood': 2}
- commit 0c034bd msg='feat: first' repo=demo-repo day=2026-12-11 OK
- commit 386695c msg='fix: second (ünï)' repo=demo-repo day=2026-12-11 OK
- commit e57e202 msg='chore: third' repo=demo-repo day=2026-12-11 OK
- mood events seen by garden: ['sad', 'love']
- command events written: 5 (garden ignores them, by design)
- perms file/dir = ('0o600', '0o700')

### 3. Tailing + restart with saved cursor: only new events, none lost/doubled - PASS
- poll1=3, after restart=2, extra poll=0, hashes=['c041c7d', '6adcb8a', '2b8041e', '4a3e9fb', 'b45e766']

### 4. log_commit_messages=false -> message null, garden handles it - PASS
- data={'repo': 'demo-repo', 'branch': 'main', 'hash': '1977c1b', 'message': None}; garden CommitEvent=[CommitEvent(hash='1977c1b', day=datetime.date(2026, 12, 11), message='', repo='demo-repo', source='events')]

### 5. Long/unicode commit message cut to <4096 bytes, valid UTF-8, garden parses - PASS
- subject=6306 bytes, line=4077 bytes (+nl=4078), garden msg=3921 bytes, hash 90104c3

### 6. Trim (new inode): garden re-reads, model counts no commit twice - PASS
- trims=5 (inode changes True), commits counted=400 of 400, new-flags=400, sum(day_counts)=400
- re-read from stale cursor added 0 new (must be 0); commits lost to trim between polls=0 (accepted by contract if polled rarely)

### 7. Concurrency: writer process appends 200 commits while garden polls - PASS
- polls=9245 lines=200 parsed=200 distinct=200 dup=0

### 8. Contract text diff between the two SOWs - FAIL
- rule 'Clock' differs
- garden SOW lacks rule 'NFS caveat'
- garden SOW lacks rule 'Permissions'
- rule 'Reading' differs
- goblin SOW lacks rule 'Size'
- garden SOW lacks rule 'Size / trim'
- rule 'Writing' differs
- event `command` data: goblin='`name` (first word only; `null` when the shell did not recognise it as a command, which includes every exit 127), `exit_code`, `duration_ms`' garden='`name` (first word only), `exit_code`, `duration_ms`'
- event `commit` data: goblin='`repo`, `branch` (`"HEAD"` when detached), `hash` (short, as `git log --format=%h`), `message` (subject line; `null` when `log_commit_messages = false`)' garden='`repo`, `branch`, `hash` (short), `message`'
- event `norminette` data: goblin='`ok` (bool), `errors` (int or null; always null in prompt-goblin v1)' garden='`ok` (bool), `errors` (int or null)'
- (SOW text claims 'identical in all three SOWs'; any diff above breaks that claim)
