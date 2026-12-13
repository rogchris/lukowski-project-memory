# Configuration and recovery

## Local Compose

The defaults require no .env file. Copy .env.example to .env to change
BRAIN_PORT to a free port between 1024 and 65535. Recreate the service and
use that port in the URL. Export BRAIN_PORT in the host shell as well when
running the smoke script. The port is part of the token audience.

The launcher in src/big_brain/local.py generates an RSA key in tmpfs on each
start and uses a reserved issuer identifier. Docker publishes only on IPv4
loopback. The server listens on the container interface so keep the Compose
network private. Do not expose this setup to the internet or share Docker access.
The service runs as UID 10001 with a read-only root filesystem.
The memory volume holds plaintext data under /data. Protect the host and backups.

| Symptom | Check |
| --- | --- |
| Startup fails | Run docker compose ps and docker compose logs brain. Check port conflicts and volume ownership. |
| 401 | Generate a new token. Verify the Authorization header and system clock. |
| 421 or 403 | Match the numeric host, port and Origin exactly. |
| UNKNOWN_TOOL | Check spelling, project, scope and grant. Denials can hide a tool. |
| IDEMPOTENCY_CONFLICT | Restore the original payload for retries or choose a new key for a new entry. |
| configuration_invalid | Check environment names, file modes, JSON and key lengths. Values are intentionally omitted from logs. |
| Audit unavailable | Check free space and permissions. Stop and archive audit.jsonl privately before the 50 MiB limit. Preserve audit-key. |

## Operator-managed Linux service

Use Python 3.12.16 with FTS5 and uv 0.13.12. This mode requires your own
token issuer and is separate from the local launcher. Use private directories
(mode 0700) and regular files (0600) owned by the service account. Set
BIG_BRAIN_ENABLED_MODULES to `["knowledge"]`, BIG_BRAIN_KNOWLEDGE_DIR to an
absolute directory and BIG_BRAIN_SECURITY_FILE to an absolute security.json path.
Run `uv run --locked big-brain --http`. Default HTTP is 127.0.0.1 on port 8765.
BIG_BRAIN_HTTP_HOST accepts numeric loopback only. BIG_BRAIN_HTTP_PORT sets
the port. For a trusted TLS proxy set both BIG_BRAIN_HTTP_SOCKET to a protected
absolute .sock path and BIG_BRAIN_RESOURCE_URL to the exact HTTPS URL ending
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
For IMAP add mail to the enabled list and set BIG_BRAIN_MAIL_FILE to a private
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
