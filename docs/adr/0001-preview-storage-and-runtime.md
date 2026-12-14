# ADR 0001 · SQLite and Alpine Stable for the first preview

Status: Accepted
Date: 2026-12-13

## Context

LPM serves a local project memory through MCP. The existing store uses SQLite
transactions and FTS5 with literal search. Its one-service installation needs no
database account. PostgreSQL could support independent concurrent writers,
multiple server instances and database-level project isolation, at the cost of
another service, credentials, migrations and a new operational test matrix.

## Decision

Use SQLite/FTS5 and Alpine Stable for the first public preview. The architecture
decision does not qualify the current image for distribution. Track source and
container readiness separately under the [release gates](../releases.md).

Maintain one database backend. Permanent support for both SQLite and PostgreSQL
is rejected because it duplicates search semantics, isolation checks, migrations
and recovery procedures. Keep PostgreSQL as an unscheduled decision in the
[backlog](../roadmap.md). Reopen only for measured write contention or missed
latency targets, a need for multiple LPM instances, or a concrete requirement for
database-enforced project isolation.

## 2026-12-14 implementation review

Alpine Stable remains the preferred container runtime. The Debian/Astral
candidate verified patched SQLite on both architectures and passed the
functional rehearsal. Its remaining package findings, additional bundled
library redistribution work and larger images leave the alternative on hold.
The [qualification record](../container-qualification.md) records the
comparison and the Stable update and release gates. This ends the base-image
evaluation.
