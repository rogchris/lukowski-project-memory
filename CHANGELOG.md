# Changelog

## Unreleased

- Search now finds words written with a leading `#` or `+`, such as `#42`.
- A malformed or oversized MIME message no longer blocks listing or searching a mail folder.
- Mail text is extracted from nested HTML alternatives, HTML without a closing head tag and
  ISO-8859-15 content. Words in adjacent headings and similar blocks stay separate.
- Cold volume archives accept the SQLite rollback journal left by an interrupted write.
- The container image includes the pending Alpine fixes for busybox, krb5, SQLite and ssl_client.

## Unreleased (0.1.0)

- Switched to Alpine and checked FTS5 during image build.
- Added a read-only demo client, optional local agents and scoped offline duplicate review.
- Added full volume recovery checks, audit warning and missing-key protection.
- Capped SQLite growth, marked excerpts untrusted and tightened backup validation.
- Project memory over Streamable HTTP with SQLite search, idempotent writes and replacement links.
- Token verification, project grants, audit logging and optional read-only IMAP.
- Local Compose setup, smoke example and online SQLite snapshot utility.

No stable release has been published.

## Preview naming

The preview uses the Lukowski Project Memory package, command and MCP server identity. See the
[upgrade notes](docs/rebranding.md) for private preview users.
