# Contributing

The project is in private evaluation. External contributions will open after
publication. Project contributions are licensed under [Apache 2.0](LICENSE).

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

Start in src/lukowski-project-memory/modules/knowledge/module.py for storage, core/tools.py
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

## Questions, reports and proposals

Use [Discussions](https://github.com/rogchris/lukowski-project-memory/discussions) Q&A for
setup questions, Ideas for a concrete use case, General for project feedback,
and Show and tell for a workflow you have tried. Search first and include
versions and synthetic examples. Use the issue forms for reproducible bugs
and scoped improvements. Follow [SECURITY.md](SECURITY.md) for private reports.

## Maintainer workflow

1. Confirm the problem and search for duplicates. Ask for a minimal synthetic
   reproduction when needed. Apply an issue type and the relevant component.
   Use priority: release only for a named release gate. Use good first issue
   when a newcomer can verify the change, and help wanted for targeted requests.
2. Keep untriaged work in Backlog. Move scoped work to Ready, claimed work
   to In Progress and a reviewable change to In Review. Close verified work
   as Done. Use a milestone only when the work belongs to its stated scope.
3. Link the issue from the pull request. Review scope, user-visible behavior
   and test evidence. Squash focused changes once CI is green and substantive
   feedback is resolved. Review Dependabot updates separately.
4. Decide release scope in the milestone. Check the exact release commit,
   release notes and artifacts using the [release procedure](docs/releases.md).
   Record unresolved gates before scheduling publication.
