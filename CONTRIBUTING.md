# Contributing

The project is in private evaluation pending license approval. External
contributions will open after licensing and publication.

Use Linux, Python 3.12.16 with SQLite FTS5, and uv 0.13.12. Work on a short
feature/ or fix/ branch from main. Keep each pull request focused.

```sh
uv sync --locked --group audit
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest -q
```

Tests block network access. Use temporary files, synthetic issuers and fake
mail peers. Run the README smoke test for transport or packaging changes.
The CI workflow also audits dependencies and scans Git history.

Start in src/big_brain/modules/knowledge/module.py for storage, core/tools.py
for validation and dispatch, security/ for grants, tokens and audit, and
transports/ for HTTP and MCP. For a new tool define input and output types,
register the handler and scope, and test both allowed and denied calls.
Keep comments and docs in English. Update CHANGELOG.md and dependency
metadata when relevant. Never include local data or credentials.

Open a pull request describing behavior, risks and tests. Wait for green CI
and review before merging. See [release procedure](docs/releases.md).

## Local setup

Use Linux or WSL with the checkout on a Linux filesystem for POSIX file tests.
Use Docker Desktop with Linux containers for the quickstart on Windows.
Check SQLite with `uv run --locked python -c "import sqlite3; print(sqlite3.sqlite_version)"`.
Use a current patched SQLite with FTS5, preferably 3.54.1 or later.
After the unit suite, run `sh examples/restore-check.sh` on a disposable
Docker host with a free port. It creates two isolated projects and cleans
them up on exit. Never use production credentials or volumes for development.
