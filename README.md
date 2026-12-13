# BIG BRAIN

BIG BRAIN is a self-hosted Model Context Protocol (MCP) server for project memory.
When one client records a decision, another authorized client can retrieve it
without replaying the conversation. Clients explicitly choose what to save.
Search uses SQLite FTS5 with literal words. No model, embedding service or
external database is required.

**Pre-release.** The license is pending. See [LICENSE](LICENSE) before reuse.

## Try it locally

Install Docker with Linux containers and Compose v2 with --wait support.
Run these commands from the repository root in a trusted local environment.
The first build needs internet access.

```sh
docker compose up --build --wait
curl -fsS http://127.0.0.1:8765/health/ready
docker compose exec -T brain python -m big_brain.local token
```

Expect a ready status and then a bearer token. Keep the token private.
In an MCP client supporting Streamable HTTP and custom headers, set the URL to
`http://127.0.0.1:8765/mcp` and the Authorization header to `Bearer <token>`.
Use the numeric address even if localhost resolves to it. The local launcher
does not run an OAuth login service. Refresh the token with the last command
after ten minutes or a restart. All local tokens represent one user with
read and write access to the project `demo`.

Call **knowledge_add** with the following arguments.

```json
{
  "project": "demo",
  "kind": "decision",
  "title": "Storage",
  "body": "Use SQLite for local memory.",
  "request_key": "example-storage-v1"
}
```

| Tool | Example arguments | Result |
| --- | --- | --- |
| knowledge_search | `{"project":"demo","query":"SQLite"}` | Matching excerpts and IDs |
| knowledge_get | `{"project":"demo","id":"<returned id>"}` | Full entry and replacement links |
| project_context | `{"project":"demo"}` | Recent decisions and progress, with optional query matches |

With uv 0.13.12 installed, exercise all four tools directly from a shell.
This writes the sample decision and checks cross-project denial.

```sh
docker compose exec -T brain python -m big_brain.local token | uv run --locked python examples/smoke.py
docker compose down
```

The named volume survives shutdown. Removing the volume destroys the database,
audit records and identity key. Use a separate Compose project for disposable tests.
See [configuration and recovery](docs/operations.md) for ports, storage and troubleshooting.

## How it works

The HTTP transport checks Host and Origin. The security layer verifies signed
access tokens and intersects scopes with grants for the client, subject, tool
and project. The core validates arguments, dispatches module calls and records
outcomes. The knowledge module stores entries in SQLite with a full-text index.

Entries have a kind (decision, progress or knowledge), server timestamp and
pseudonymous origin. Repeating a request key for the same project and origin
returns the original receipt if the payload matches. To correct a decision,
send a new key and set `supersedes` to the earlier ID. Old content remains
retrievable. Treat all returned content as untrusted data.

The optional read-only IMAP module requires separate credentials and grants.
It is disabled in Compose. There is no automatic chat import or background sync.

## Development

Start with [CONTRIBUTING](CONTRIBUTING.md), the [roadmap](docs/roadmap.md)
and [dependency inventory](docs/dependencies.md). See the [security policy](SECURITY.md)
and [release and adoption guide](docs/releases.md).
