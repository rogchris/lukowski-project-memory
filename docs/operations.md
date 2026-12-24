# Configuration and recovery

## Local Compose

The defaults require no .env file. Copy .env.example to .env to change
LUKOWSKI_PROJECT_MEMORY_PORT to a free port between 1024 and 65535. Recreate the service and
use that port in the URL. Export LUKOWSKI_PROJECT_MEMORY_PORT in the host shell as well when
running the smoke script. The port is part of the token audience.

The launcher in src/lukowski-project-memory/local.py generates an RSA key in tmpfs on each
start and uses a reserved issuer identifier. Docker publishes only on IPv4
loopback. The server listens on the container interface so keep the Compose
network private. Do not expose this setup to the internet or share Docker access.
The service runs as UID 10001 with a read-only root filesystem.
The memory volume holds plaintext data under /data. Protect the host and backups.

| Symptom | Check |
| --- | --- |
| Startup fails | Run docker compose ps and docker compose logs brain. Check port conflicts and volume ownership. |
| 429 | Honor Retry-After. If a new MCP session repeatedly fails to connect, pause for 25 seconds without requests before reopening it. Reissuing a token does not reset the client budget. |
| 401 | Generate a new token. Verify the Authorization header and system clock. |
| 421 or 403 | Match the numeric host, port and Origin exactly. |
| UNKNOWN_TOOL | Check spelling, project, scope and grant. Denials can hide a tool. |
| IDEMPOTENCY_CONFLICT | Restore the original payload for retries or choose a new key for a new entry. |
| configuration_invalid | Check environment names, file modes, JSON and key lengths. Values are intentionally omitted from logs. |
| Audit unavailable | Check free space and permissions. At audit_near_capacity (90%, once per process), stop and archive audit.jsonl privately before the 50 MiB limit. Preserve audit-key. |

## Operator-managed Linux service

The preview qualification target is Ubuntu 24.04 LTS on x86-64 with
[Astral CPython 3.12.16, build 20261211](https://github.com/astral-sh/python-build-standalone/releases/tag/20261211)
and uv 0.13.15. The tested Python artifact is
`cpython-3.12.16+20261211-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz`
with SHA-256
`cd332a11067f6b347839bc5f88a350b0bc00437a1e1db7629d66e03a7d4fba56`.
Verify SQLite 3.55.0 and working FTS5 in the selected interpreter before
opening any LPM database. The Ubuntu system Python and other builds with the
same Python version may load a different SQLite. Native Windows is outside
the supported preview scope because the service relies on POSIX ownership
and permissions.

For a fresh checkout, use the absolute path to the verified Python binary.
Use the same interpreter for a wheel install in a separate environment.

```sh
export LPM_PYTHON=/absolute/path/to/python/bin/python3
"$LPM_PYTHON" -c 'import sqlite3; db=sqlite3.connect(":memory:"); print(sqlite3.sqlite_version, db.execute("select sqlite_source_id()").fetchone()[0]); db.execute("CREATE VIRTUAL TABLE probe USING fts5(body)")'
uv sync --locked --no-default-groups --no-python-downloads --python "$LPM_PYTHON"
# To install the built wheel instead:
uv venv --python "$LPM_PYTHON" .venv-wheel
uv pip install --python .venv-wheel/bin/python /absolute/path/to/lukowski_project_memory-0.1.0-py3-none-any.whl
```

This mode requires your own
token issuer and is separate from the local launcher. Use private directories
(mode 0700) and regular files (0600) owned by the service account. Set
LUKOWSKI_PROJECT_MEMORY_ENABLED_MODULES to `["knowledge"]`, LUKOWSKI_PROJECT_MEMORY_KNOWLEDGE_DIR to an
absolute directory and LUKOWSKI_PROJECT_MEMORY_SECURITY_FILE to an absolute security.json path.
Run `.venv/bin/lukowski-project-memory --http` or `.venv-wheel/bin/lukowski-project-memory --http` from the chosen installation. Default HTTP is 127.0.0.1 on port 8765.
LUKOWSKI_PROJECT_MEMORY_HTTP_HOST accepts numeric loopback only. LUKOWSKI_PROJECT_MEMORY_HTTP_PORT sets
the port. For a trusted TLS proxy set both LUKOWSKI_PROJECT_MEMORY_HTTP_SOCKET to a protected
absolute .sock path and LUKOWSKI_PROJECT_MEMORY_RESOURCE_URL to the exact HTTPS URL ending
in /mcp. Preserve Host and Origin. Never publish the socket.

Example security.json with paths relative to its directory

```json
{
  "issuer": "https://issuer.example.invalid",
  "jwks_file": "jwks.json",
  "grants_file": "grants.json",
  "audit_key_file": "audit-key",
  "audit_file": "audit.jsonl"
}
```

Replace the issuer, provision its public RSA JWKS and generate a persistent
32-byte random audit-key. Use RS256 access tokens with typ at+jwt, kid, iss,
aud (exact resource URL), sub, client_id, jti, iat, exp and space-separated
scope. Lifetime is at most 600 seconds. Restart after JWKS changes.
Example grants.json for a client with knowledge.read

```json
[{
  "subject": "reader",
  "client_id": "example",
  "tools": ["project_context", "knowledge_search", "knowledge_get"],
  "objects": {
    "project_context": ["demo"],
    "knowledge_search": ["demo"],
    "knowledge_get": ["demo"]
  }
}]
```

For writes add knowledge_add in both tools and objects and issue knowledge.write.
For IMAP add mail to the enabled list and set LUKOWSKI_PROJECT_MEMORY_MAIL_FILE to a private
JSON file like the following. Supply a separate password file and a random
32-byte cursor key. Use an account with minimum rights. TLS uses port 993.

```json
{"host":"mail.example.invalid","username":"reader@example.invalid",
 "password_file":"mail.key","cursor_key_file":"cursor.key","folders":{"inbox":"INBOX"}}
```

Grant folder aliases per tool. See MAIL_SCOPES in modules/mail/module.py and
tests/integration/test_mail.py for concrete examples. Text attachment retrieval
requires an explicit allow_text_attachment_downloads setting.

## Backup

For Compose, stop the service and take a private snapshot of the entire
volume with ownership and modes preserved. Restart only after the snapshot.
For a live Linux database use
`python deploy/knowledge-backup.py /absolute/live/knowledge.sqlite3 /absolute/staging/snapshot.sqlite3`
with two separate private directories and a new target. Back up the audit key,
audit trail and operator configuration separately. Restore into an empty,
isolated volume with the service stopped. Never mix old WAL files with a
snapshot. Verify integrity, expected entries and grants before switching over.

## Cold volume rehearsal

Use Python 3.12 and Docker Compose from the checkout root. The helper is
for the stock Compose layout and trusted local operators. Put the archive
outside the checkout on private encrypted storage. Keep every other writer
stopped throughout the copy. Never restore an archive from an unknown source.
Use a *new* project name and a directory you control.

```sh
docker compose stop
python examples/volume.py backup ../memory.tar
export COMPOSE_PROJECT_NAME=brain-recovery
docker compose build
python examples/volume.py restore ../memory.tar
docker compose up --wait
docker compose exec -T brain python -m lukowski_project_memory.local token reader
```

The archive contains the full data volume including the audit key, database,
audit log and any SQLite sidecars. It excludes tmpfs signing keys and host
configuration. Preserve configuration separately. The helper checks required
filenames, member types and private file permissions, refuses existing output
files and rejects populated destinations. On Windows protect the directory
with a private ACL. A failure can leave a partial archive or target. Keep the
original and retry in a fresh directory or volume. Archive validation does
not authenticate a backup. Verify a separately protected checksum before use.

Compare a known entry and a search result, check the project grant, renew
credentials and confirm the same retry receipt. If you ran the demo, use
`docker compose exec -T brain python -m lukowski_project_memory.demo review`.
Stop the recovery instance with `docker compose down`, unset COMPOSE_PROJECT_NAME
and start the original service only after deciding which copy is authoritative.
Never allow two services to write the same volume. For disposable tests run
`sh examples/restore-check.sh` with uv dependencies installed and a free port.

## Storage and trust boundaries

The service limits growth of the main SQLite file to 1 GiB per database across
all projects. It does not truncate larger existing files. LIMIT_EXCEEDED can
mean that a write needs another page or the filesystem is full. Stop imports,
check free space and take a verified backup before maintenance. Plan capacity
for SQLite journals, temporary files, backups and the separate audit log.
This is not a filesystem quota. The maximum applies to service connections.
A writer can still consume shared capacity. Restrict write grants accordingly.

Retrieved titles, bodies and excerpts can contain hostile instructions.
The server stores them as text and marks returned records untrusted. Clients
must enforce their own tool permissions, avoid interpolating notes into
commands and require independent authorization for consequential actions.
Never derive a project grant or a token from a retrieved entry.

For backups use a dedicated directory accessible only to the operator.
Prevent concurrent edits to the archive and verify its checksum through a
trusted channel. The helper validates the same open stream it restores.
It cannot authenticate the creator or establish the safety of SQLite content.

### SQLite security and backup trust

Native installations use the SQLite library supplied by Python or its
distribution. The exception is `--stdio`. It checks that library at startup and
switches to the SQLite 3.55.0 build in `sqlean.py` when the fix is missing.
For the HTTP service and the offline tools, before opening an
existing knowledge database, confirm the vendor has applied the
[November 2026 FTS5 fix](https://sqlite.org/src/info/02e598c973). Check
the linked runtime with the Python command below. Distribution backports
can retain the same version string. Verify the patch with the distributor.

```sh
python -c 'import sqlite3; print(sqlite3.sqlite_version, sqlite3.connect(":memory:").execute("select sqlite_source_id()").fetchone()[0])'
```

Recover only from backups made by a trusted operator. Archive structure and
integrity checks do not authenticate the provenance of the database.

The finding concerns FTS5 processing of a corrupt database. The upstream fix
is included in SQLite 3.55.0. The earliest affected version is unconfirmed.
LPM's MCP tools do not accept database files. Opening recovered files and
running offline review or backup tools still crosses a file trust boundary.

| Installation | Required evidence before use |
| --- | --- |
| Alpine container or Compose built from the current pins | The qualified candidate on AMD64 and ARM64 uses Alpine v3.25 sqlite-libs 3.54.1-r0. A fix was not verified. Wait for a vendor-fixed Stable package, update the pins as needed, and verify the loaded library on both images. |
| Local `--stdio` server | None. An unpatched runtime is replaced or refused at startup. |
| Native source checkout, operator-managed service or installed wheel | Check the exact Python interpreter used by the app and any offline tools. Require upstream 3.55.0 or a later release carrying the fix, or documented vendor evidence of an equivalent backport. Also verify FTS5 is enabled. |

For a public preview, apply the runtime requirement before opening any LPM
database, including a new deployment that might later receive a restore. Keep
the service local or behind the documented trusted operator controls. Restore
only operator-created, authenticated snapshots, first in an isolated instance.
