---
{"schema":"wellmanifest.docs/document/v1","id":"willset-settings-runtime","kind":"information","version":"1.1.0","status":"implemented","owner":"semcod/willset","repositories":["semcod/willset"],"source_revision":"e47786c4c094136cc1f3ffb95d140aad628a389f","created_at":"2026-10-07","updated_at":"2026-10-13","review_after":"2026-11-07","evidence":["operations/tests/test_settings.py","operations/tests/test_audit_chain.py","operations/benchmarks/integrity.py","operations/standards.lock.json","project/ticket-001/intent.json"]}
---

# Willset: extensible SQLite settings

<!-- docs:section purpose -->
Willset stores typed desired configuration for systems, applications, plugins,
clones and cloud resources in one SQLite database. It imposes no fixed list or
count of options. Each new option is registered with a type and default value.
The registry is separate from applying configuration to a live operating system.

<!-- docs:section scope -->
This version provides POSIX local CLI, audited SQL writes, canonical Action URI,
Dockuri NDJSON over stdio/private Linux Unix sockets, a Willman plugin entry point,
a Taskand-compatible one-shot JSON process entry, and deterministic compilation
of Polish/English text or already transcribed speech. It does not include speech
recognition, remote HTTP authentication, cloud provider drivers or arbitrary root
shell execution. A resource URN describes a target; it does not establish a remote
connection or grant access to that target.

<!-- docs:section evidence -->
The regression suite covers typed defaults, rollback, stale revisions, two writers,
SQL authorization, malicious transport arguments, URI/stdio parity, private sockets,
worker recovery and Taskand exit codes. `operations/standards.lock.json` pins exact
committed artifacts from the four requested standards. APX/Dockuri manifests validate
against those pinned schemas. Schema validity is not full APX/Taskand certification,
signed execution evidence or a successful protected publication.

Local performance measurements alternated three pairs of DELETE/WAL runs, each
with 30 identical CAS + audit writes and `synchronous=FULL`. Median of per-run
medians: DELETE 10.346 ms, WAL 3.516 ms (66% lower). Fifty warm stdio ping round
trips had median 0.033 ms; ten cold CLI reads had median 40.218 ms. These are
warm-cache synthetic measurements on this host, not network/provider latencies.
New databases use WAL with FULL durability. Existing databases are not silently
migrated between journal modes. Gate and runtime changes are separate evidence.

<!-- docs:section content -->
## Installation and CLI

From this ticket checkout, install into an isolated environment:

```sh
python3 -m venv ~/.local/share/willset/venv
~/.local/share/willset/venv/bin/python -m pip install .
WILLSET=~/.local/share/willset/venv/bin/willset
export WILLSET_DB="$HOME/.local/share/willset/settings.sqlite"
"$WILLSET" init
"$WILLSET" define chrome.restore_tabs boolean true
"$WILLSET" get urn:willset:system:nvidia chrome.restore_tabs
"$WILLSET" set urn:willset:system:nvidia chrome.restore_tabs false --expect 0
"$WILLSET" history
"$WILLSET" verify
```

`init` refuses to overwrite an existing database. The database is private (0600).
Symlink database paths and writable untrusted parent directories are rejected.
Only root or the database's OS owner can write through the runtime. No `--admin`,
voice phrase, URI parameter or JSON `ctx` field grants privilege. A system-wide
registry may be initialized by root in a root-owned private directory; administrators
then use the operating system's normal authorization to invoke the CLI.

Supported types: `boolean`, `integer`, `number`, `string`, `object`, `array`, `null`,
`secret-ref`. Secret options must be declared as `secret-ref` and store a
`urn:secret:...` reference; this runtime never resolves or reads the referenced secret.
Registering an identical definition again succeeds without duplicating its audit,
so installers can be safely rerun. Definitions are immutable. A type change requires a new key or an explicit future
schema migration. Values are addressed by `(target URN, option key)`. Targets are
independent, with declared defaults; there is no implicit inheritance or precedence.

Every write requires the observed revision: 0 means no override yet, 1 is the first
override. A stale write fails atomically. Reset a value by setting its declared
default with the current revision; deleting revision history is rejected.

## SQL

```sh
"$WILLSET" sql 'SELECT key,kind,default_json FROM definitions ORDER BY key'
"$WILLSET" sql 'SELECT * FROM settings WHERE target=?' \
  --params '["urn:willset:system:nvidia"]'
"$WILLSET" sql --write \
  'UPDATE settings SET value_json=?,expected_revision=? WHERE target=? AND key=?' \
  --params '["true",1,"urn:willset:system:nvidia","chrome.restore_tabs"]'
```

The writable `settings` view validates types and revisions with triggers, updating
the value and audit together. Query SQL cannot mutate. Write SQL cannot alter schema,
attach databases, load extensions, or update definitions/internal values/audit directly.
Use `define` to register options. A multirow update with any stale revision rolls back
all its changes. Direct file access by its OS owner/root is outside this API boundary;
the audit integrity section below says what such access can and cannot hide.

## Audit integrity

Schema 2 applies the wellmanifest/data-plane audit pattern to willset:

- **Hash chain:** every audit record carries `event_hash`, the `sha256` of the
  compact JSON array `[previous hash hex, at, uid, target, key, old_json,
  new_json, revision]`, with 32 zero bytes before the first record. The
  previous hash fixes the order. `define`, the `settings` view triggers (used by
  CLI, URI, IPC and `sql --write`) compute the link in the same statement that
  inserts the record, so a write touches no extra page.
- **Append-only history:** triggers reject `UPDATE` and `DELETE` on `audit` and
  any insert without a link, including from connections that bypass willset's
  SQL authorizer.
- **Verification:** `verify` (or `Store.verify()`) recomputes the chain, replays
  the history and checks that `definitions` and `stored_values` match it.
  Revisions must follow each other and `old_json` must equal the previous value.
  It prints the problems and the chain head and exits 1 on any problem.
- **Migration:** opening a schema 1 database writable once chains its existing
  history in one transaction and moves it to schema 2. Read-only commands still
  open schema 1, and `verify` reports that the chain is missing.

The chain makes rewriting history evident; it is not a signature. An OS owner or
root can drop the triggers and recompute every link, or cut records from the end.
Keep the `head` printed by `verify` outside the database (for example in an
operations log) to detect those rewrites.

## Installation, plugin and cloud configuration examples

```sh
"$WILLSET" define app.willmux.https boolean true
"$WILLSET" define plugin.voice.enabled boolean false
"$WILLSET" define cloud.region string '"eu-central-1"'
"$WILLSET" define cloud.credential secret-ref '"urn:secret:cloud:primary"'
"$WILLSET" set urn:willset:app:willmux app.willmux.https true --expect 0
"$WILLSET" set urn:willset:plugin:voice plugin.voice.enabled true --expect 0
"$WILLSET" set urn:willset:cloud:demo cloud.region '"eu-west-1"' --expect 0
```

Installers may register options and query them without hardcoded configuration
files. The above commands save desired values; provider/application adapters must
explicitly validate authority and apply them. They do not configure AWS or change
the existing Willmux TLS service on their own.

## Voice, URI and Willman

```sh
URI=$("$WILLSET" compile \
  'ustaw chrome.restore_tabs na false dla urn:willset:system:minis rewizja 0')
"$WILLSET" invoke "$URI"
```

Compilation returns an RFC3986 URI candidate and makes no database change. Both
`ustaw KEY na JSON dla URN rewizja N` and `set KEY to JSON for URN revision N`
are recognized. Ambiguous commands are rejected; no unconstrained LLM execution
or fuzzy matching of privileged changes is used.

Installing this wheel into a Willman environment exposes the existing
`willman.operations` plugin entry point without editing Willman source:

```sh
willman catalog
willman submit 'Ustaw opcję' \
  --uri 'willman://operation/willset.settings/v1' \
  --input '{"database":"/absolute/private/settings.sqlite","uri":"willset://settings/get?target=urn%3Awillset%3Asystem%3Anvidia&key=chrome.restore_tabs"}'
```

Willman must authenticate callers before launching a privileged operation; the
adapter uses its runner's OS identity. Installing this plugin does not make an
unauthenticated Willman web service safe to run as root.

## Dockuri and Taskand transports

```sh
printf '%s\n' '{"id":"health","proc":"system.ping","args":{}}' | "$WILLSET" worker
mkdir -m 700 "$HOME/.local/share/willset/run"
"$WILLSET" serve --socket "$HOME/.local/share/willset/run/willset.sock"
```

Dockuri frames contain `id`, `proc`, `args`, optional `ctx` and `shm:null`.
Responses have `ok`, `result`, `error` and microsecond timing. The resident worker
avoids interpreter startup per request. The 0600 Linux socket checks `SO_PEERCRED`;
the authenticated peer UID is recorded in audit. `ctx` never supplies authority.
Bad UTF-8 clients cannot terminate the daemon. SIGTERM closes the owned socket.

Taskand runners can execute the installed command as a subprocess with this exact
stdin contract:

```sh
printf '%s\n' '{"uri":"willset://settings/get?target=urn%3Awillset%3Asystem%3Anvidia&key=chrome.restore_tabs"}' | "$WILLSET" task
```

Exit 0 indicates a JSON result, 1 an OS/runtime failure, and 2 a rejected contract.
Full capsules, digital-twin gates and signed execution receipts remain separately
required for a production Taskand deployment.

<!-- docs:section limitations -->
This local candidate is not remotely published. The new repository returned GitHub
HTTP404, which means absent or inaccessible, not permission to create it. Protected
OneDev/Validator profile and bootstrap authority must be established before delivery.
Governance ticket-002 must publish before runtime ticket-001. No checks are waived.
There is no promise that every operating-system option already has an adapter.
IPv4/HTTPS/cloud transports must reuse authenticated dispatch and trusted identities,
not forward an arbitrary `admin:true` field to this runtime.

<!-- docs:section next_actions -->
1. Publish through the protected controller after repository profile/bootstrap setup.
2. Add a bounded Willmux/Twinerd settings application adapter with reversible receipts.
3. Add authenticated remote access (mTLS or SSH adapter), role/scope grants and request
   idempotency before exposing writes to multiple remote users.
4. Qualify an actual Taskand capsule in a digital twin; add a speech recognizer upstream
   of deterministic compilation and constrained LLM fallback only with validated schemas.
5. Measure resident IPC and SQLite writes on realistic option catalogs; retain durable
   sync by default. Database backup/export and migrations require an explicit lifecycle.
