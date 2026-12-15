<!-- mcp-name: io.github.rogchris/lukowski-project-memory -->

<img src="docs/assets/logo.svg" width="82" alt="Lukowski Project Memory logo">

# Lukowski Project Memory

**Persistent context. Controlled access.**

[![CI](https://github.com/rogchris/lukowski-project-memory/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/rogchris/lukowski-project-memory/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/lukowski-project-memory)](https://pypi.org/project/lukowski-project-memory/)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-354875)](pyproject.toml)
[![Lukowski Project Memory MCP server – quality and maintenance score on Glama](https://glama.ai/mcp/servers/rogchris/lukowski-project-memory/badges/score.svg)](https://glama.ai/mcp/servers/rogchris/lukowski-project-memory)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![GHCR: experimental](https://img.shields.io/badge/GHCR-experimental-orange)](https://github.com/rogchris/lukowski-project-memory/releases/tag/container-v0.1.0-experimental.1)
[![Experimental container: Cosign signed](https://img.shields.io/badge/Experimental%20container-Cosign%20signed-blue)](https://github.com/rogchris/lukowski-project-memory/releases/tag/container-v0.1.0-experimental.1)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![PyPI downloads](https://img.shields.io/pypi/dm/lukowski-project-memory)](https://pypi.org/project/lukowski-project-memory/)
[![Source release](https://img.shields.io/badge/Source%20release-v0.1.0-blue)](https://github.com/rogchris/lukowski-project-memory/releases/tag/v0.1.0)
[![Code style: Ruff](https://img.shields.io/badge/Code%20style-Ruff-261230?logo=ruff)](https://docs.astral.sh/ruff/)
[![Package manager: uv](https://img.shields.io/badge/Package%20manager-uv-7545b5?logo=uv)](https://docs.astral.sh/uv/)

Lukowski Project Memory is a product by Lukowski. It is a self-hosted MCP server for developers who switch between agents.
A planner records why exports use UTC. Tomorrow a reviewer can check that decision
without receiving the original chat or permission to write. SQLite stores the notes
and searches them locally. No embedding service, model account or separate database is required.

**Preview candidate · 0.1.0.** Licensed under [Apache 2.0](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md).

## Install from PyPI on Linux

The public preview was verified on Ubuntu 24.04 LTS x86-64 with
[Astral CPython 3.12.16 build 20261211](https://github.com/astral-sh/python-build-standalone/releases/tag/20261211).
Use the verified Python binary and confirm that it loads SQLite 3.55.0 with
FTS5 enabled. A different Python build can load a different SQLite library.
See the [runtime and backup requirements](docs/operations.md#sqlite-security-and-backup-trust).

```sh
export LPM_PYTHON=/absolute/path/to/python/bin/python3
"$LPM_PYTHON" -c 'import sqlite3; db=sqlite3.connect(":memory:"); print(sqlite3.sqlite_version, db.execute("select sqlite_source_id()").fetchone()[0]); db.execute("CREATE VIRTUAL TABLE probe USING fts5(body)")'
"$LPM_PYTHON" -m venv .venv
.venv/bin/python -m pip install lukowski-project-memory==0.1.0
```

[Configure the native service](docs/operations.md#operator-managed-linux-service)
with a trusted issuer and project grants before running
`.venv/bin/lukowski-project-memory --http`. Native Windows is currently
unsupported. Container distribution remains on hold. The Docker handoff
below is retained for release qualification.

## MCP Registry and stdio

Run uvx --from lukowski-project-memory==0.1.1 lukowski-project-memory --glama on Linux with the patched SQLite runtime described above. The stdio profile uses a temporary demo project and removes its data on exit.

## Try a handoff

Use Docker with Linux containers and Compose v2 or later with
`--wait` support. The first build downloads dependencies. Port 8765 must be free.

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
Use [two local model agents](docs/clients.md) to try a second example with inference.

## Connect your own client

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
An [offline review example](docs/review.md) flags exact duplicates without modifying memory.

## Guides

- [Tested clients and token renewal](docs/clients.md) · [Configuration and recovery](docs/operations.md)
- [Security policy](SECURITY.md) · [Runtime review](docs/security-review.md) · [Dependencies](docs/dependencies.md)
- [Contributing](CONTRIBUTING.md) · [Roadmap](docs/roadmap.md) · [Release procedure](docs/releases.md)
- [Product comparisons](docs/competitive-analysis.md) · [Preview notes](docs/release-notes.md)

## Maintainer

Lukowski Project Memory was created and is maintained by [Chris (rogchris)](https://github.com/rogchris). It is a product by Lukowski.
