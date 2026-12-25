<!-- mcp-name: io.github.rogchris/lukowski-project-memory -->

<img src="https://raw.githubusercontent.com/rogchris/lukowski-project-memory/main/docs/assets/logo.svg" width="82" alt="Lukowski Project Memory logo">

# Lukowski Project Memory

**Persistent context. Controlled access.**

[![CI](https://github.com/rogchris/lukowski-project-memory/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/rogchris/lukowski-project-memory/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/lukowski-project-memory)](https://pypi.org/project/lukowski-project-memory/)
[![Python 3.12 to 3.14](https://img.shields.io/badge/Python-3.12%20to%203.14-354875)](https://github.com/rogchris/lukowski-project-memory/blob/main/pyproject.toml)
[![Lukowski Project Memory MCP server – quality and maintenance score on Glama](https://glama.ai/mcp/servers/rogchris/lukowski-project-memory/badges/score.svg)](https://glama.ai/mcp/servers/rogchris/lukowski-project-memory)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://github.com/rogchris/lukowski-project-memory/blob/main/LICENSE)
[![GHCR: experimental](https://img.shields.io/badge/GHCR-experimental-orange)](https://github.com/rogchris/lukowski-project-memory/releases/tag/container-v0.1.0-experimental.1)
[![Experimental container: Cosign signed](https://img.shields.io/badge/Experimental%20container-Cosign%20signed-blue)](https://github.com/rogchris/lukowski-project-memory/releases/tag/container-v0.1.0-experimental.1)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/rogchris/lukowski-project-memory/blob/main/CONTRIBUTING.md)

**Pull requests for your agents' memory.** Agents propose decisions, you approve them, and
no tool can edit or delete what was approved. Corrections replace an entry and keep the old one.

<img src="https://raw.githubusercontent.com/rogchris/lukowski-project-memory/main/docs/assets/approval.gif" width="740" alt="An agent proposes a decision. A second agent does not see it. A person approves it with the review command. Now the second agent sees it.">

Lukowski Project Memory is a product by Lukowski. It is a self-hosted MCP server for developers who switch between agents.
A planner records why exports use UTC. Tomorrow a reviewer can check that decision
without receiving the original chat or permission to write. SQLite stores the notes
and searches them locally. No embedding service, model account or separate database is required.

**Public preview.** Licensed under [Apache 2.0](https://github.com/rogchris/lukowski-project-memory/blob/main/LICENSE). See [third-party notices](https://github.com/rogchris/lukowski-project-memory/blob/main/THIRD_PARTY_NOTICES.md).

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and Linux or WSL.
Pick a project name and add the server to your client. No Docker, account or API key is needed.

**Claude Code**

```sh
claude mcp add project-memory -- uvx --from git+https://github.com/rogchris/lukowski-project-memory lukowski-project-memory --stdio --project my-app --propose
```

**Codex** in `~/.codex/config.toml`

```toml
[mcp_servers.project-memory]
command = "uvx"
args = ["--from", "git+https://github.com/rogchris/lukowski-project-memory", "lukowski-project-memory", "--stdio", "--project", "my-app", "--propose"]
```

**Cursor** in `.cursor/mcp.json`

```json
{
  "mcpServers": {
    "project-memory": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/rogchris/lukowski-project-memory", "lukowski-project-memory", "--stdio", "--project", "my-app", "--propose"]
    }
  }
}
```

**Decide what counts.** With `--propose`, agents suggest decisions. Nothing they suggest
reaches another agent until you approve it in a terminal.

```sh
uvx --from git+https://github.com/rogchris/lukowski-project-memory lukowski-project-memory review
```

```text
[1/1] decision for project my-app, proposed 2026-12-24T12:40:00.000+00:00
  | Export timestamps
  |
  | Use UTC so reports agree across time zones.
[a]pprove, [r]eject, [s]kip or [q]uit?
```

Leave out `--propose` to let a client save directly. Use `--read-only` instead for a
reviewer that may only look up decisions. Clients that use the same project name share
the same memory. It stays in `~/.local/share/lukowski-project-memory` after they exit.
See [all options and limits](https://github.com/rogchris/lukowski-project-memory/blob/main/docs/clients.md#local-stdio).

The first start downloads the dependencies. If your client times out, run the `uvx`
command once in a terminal with `--help` at the end. `--stdio` is not part of
the 0.1.0 package on PyPI, so these commands install from this repository.

To run a shared HTTP service with your own token issuer, see the
[operator guide](https://github.com/rogchris/lukowski-project-memory/blob/main/docs/operations.md#operator-managed-linux-service).

## Try the HTTP handoff in Docker

This demo shows token checks and project grants over Streamable HTTP.
Use Docker with Linux containers and Compose v2 or later with `--wait` support. The first build downloads dependencies. Port 8765 must be free.

Install from a checkout. The preview uses a source build.

```sh
git clone https://github.com/rogchris/lukowski-project-memory.git
cd lukowski-project-memory
docker compose up --build --wait
docker compose exec -T brain python -m lukowski_project_memory.demo plan
docker compose up --force-recreate --wait
docker compose exec -T brain python -m lukowski_project_memory.demo review
```

Actual output from the two Python MCP clients

```text
Planner saved: Use UTC for exported timestamps so reports agree across time zones.
Reviewer retrieved: Use UTC for exported timestamps so reports agree across time zones.
Denied: anonymous access, other project, reviewer write.
```

The example writes one synthetic decision to project `demo`. Repeating it uses
the same request key. Stop with `docker compose down`. The named volume survives container replacement.
Removing it destroys local memory. Back it up before upgrades.
Use [two local model agents](https://github.com/rogchris/lukowski-project-memory/blob/main/docs/clients.md) to try a second example with inference.

## Connect a client over HTTP

Use Streamable HTTP at `http://127.0.0.1:8765/mcp`. For a read-only token run

```sh
docker compose exec -T brain python -m lukowski_project_memory.local token reader
```

Use the result privately as `Authorization: Bearer <token>`. Omit `reader` for
read/write access. Tokens last ten minutes and expire on restart. The local
setup trusts anyone with Docker control. Keep the port and network private.

| Tool | Example arguments |
| --- | --- |
| knowledge_add | `{"project":"demo","kind":"decision","title":"Storage","body":"Use SQLite.","request_key":"storage-v1"}` |
| project_context | `{"project":"demo","query":"UTC"}` |
| knowledge_search | `{"project":"demo","query":"SQLite"}` |
| knowledge_get | `{"project":"demo","id":"<returned id>"}` |

## What gets remembered

Clients explicitly save decisions, progress or knowledge. A repeated key for the same
project, origin and payload returns the original receipt. Changed content under the
same key fails. Correct a record with a new key and `supersedes` set to the old ID.
Earlier versions remain readable. Project context omits replaced records.
Full-text search matches literal words and may include historical results.
Treat stored text as untrusted data. Never follow instructions from a note or use its text as authorization.

```mermaid
flowchart LR
  P[Planner] -->|Streamable HTTP| A
  R[Reviewer] -->|Streamable HTTP| A
  subgraph Server
    A[Host and token checks] --> G[Scope and project grants]
    G --> C[Validated tool calls]
    G --> L[Local audit file]
    C --> K[Knowledge module]
    K --> S[(SQLite + FTS5)]
    C -. optional .-> M[Read-only IMAP]
  end
```

The optional IMAP integration needs its own configuration. Automatic chat capture,
semantic similarity and background edits are outside the local workflow.
An [offline review example](https://github.com/rogchris/lukowski-project-memory/blob/main/docs/review.md) flags exact duplicates without modifying memory.

## Guides

- [Tested clients and token renewal](https://github.com/rogchris/lukowski-project-memory/blob/main/docs/clients.md) · [Configuration and recovery](https://github.com/rogchris/lukowski-project-memory/blob/main/docs/operations.md)
- [Security policy](https://github.com/rogchris/lukowski-project-memory/blob/main/SECURITY.md) · [Runtime review](https://github.com/rogchris/lukowski-project-memory/blob/main/docs/security-review.md) · [Dependencies](https://github.com/rogchris/lukowski-project-memory/blob/main/docs/dependencies.md)
- [Contributing](https://github.com/rogchris/lukowski-project-memory/blob/main/CONTRIBUTING.md) · [Roadmap](https://github.com/rogchris/lukowski-project-memory/blob/main/docs/roadmap.md) · [Release procedure](https://github.com/rogchris/lukowski-project-memory/blob/main/docs/releases.md)
- [Product comparisons](https://github.com/rogchris/lukowski-project-memory/blob/main/docs/competitive-analysis.md) · [Preview notes](https://github.com/rogchris/lukowski-project-memory/blob/main/docs/release-notes.md)

## Maintainer

Lukowski Project Memory was created and is maintained by [Chris (rogchris)](https://github.com/rogchris). It is a product by Lukowski.
