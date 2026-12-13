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
