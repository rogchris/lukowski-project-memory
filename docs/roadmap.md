# Roadmap

The first preview focuses on one handoff between a writer and a reader.
The release scope is frozen. Only verification, documentation and fixes to
existing behavior belong in this milestone.
Exceptions are the persistent `--stdio` mode for everyday local use and human approval of proposals.

## Before distribution

- Clear naming, license and redistribution rights for each artifact.
- Check installation from the exact tag, restoration and scoped token renewal.
- Enable the reporting channel and enforce pull request checks.

## Feedback wanted

- [Desktop clients](https://github.com/rogchris/lukowski-project-memory/issues/5) — Can a new user retrieve context and renew a reader token safely?
- [Native ARM64](https://github.com/rogchris/lukowski-project-memory/issues/6) — Does the same handoff work on physical hardware?
- [Discussions](https://github.com/rogchris/lukowski-project-memory/discussions) — Which step in installation or recovery was unclear?

Include client and operating system versions and synthetic reproduction steps.
Exclude tokens, conversations and databases. Security concerns belong in the
[private reporting process](../SECURITY.md). Future work depends on observed needs.

## After the preview

Validate the desktop client and native ARM64 paths above. Improve the
PowerShell quickstart and disk planning guidance where they affect adoption.
Track work in the
[release milestones](https://github.com/rogchris/lukowski-project-memory/milestones).
Schedule further changes when concrete reports establish a need.

## Architecture backlog · unscheduled

Revisit a single-backend move to PostgreSQL only when one of the triggers in
[ADR 0001](adr/0001-preview-storage-and-runtime.md) is demonstrated. This has no
assigned release or implementation commitment.
