# Lukowski Project Memory v0.1.0 Public Preview

Persistent context. Controlled access. Lukowski Project Memory is maintained by [Chris (rogchris)](https://github.com/rogchris).

Developers can save decisions in one MCP session and retrieve them with a
read-only identity after a restart. Four knowledge tools support explicit
writes, full entries, literal search and a compact current context. The
Compose service runs without an external issuer. IMAP is optional and disabled.

## Try it

Follow the [quickstart](../README.md#try-a-handoff). Verify both the saved UTC
decision and the denied requests. Use [the SDK guide](clients.md) for a host client.

## Upgrading an evaluation installation

See the [name and configuration changes](rebranding.md). Stop writes. [Snapshot the old volume](operations.md#cold-volume-rehearsal)
and retain the old image, Compose project name and configuration. Use the
snapshot helper from this revision with the service stopped and check archive
permissions. Restore to a new project first. The database schema is unchanged.
The base changes from Debian to Alpine. The audit key is required with an
existing database. Rebuild and recreate the service, renew tokens, then test
search, grants and a retried write. Keep the original volume until sign-off.
For rollback stop writes, preserve subsequent changes and use the prior
image with its matching original data and configuration.

The main database has a 1 GiB growth ceiling. Existing larger databases are
not truncated. New writes that require more pages may return LIMIT_EXCEEDED.
Search and context entries now include an untrusted flag. Test clients that
strictly validate output schemas before upgrading.

## Limitations

Single-operator local setup, plain local storage, ten-minute manual tokens,
literal search, no deletion or automatic consolidation. The audit file has a
50 MiB limit. Native ARM hardware and live third-party IMAP/OAuth have not
been qualified. No hosted endpoint, public image or automated deployment.
Review [security](security-review.md), licensing and the [release checklist](releases.md)
before moving from the candidate to publication.

The source and container previews have independent release gates. The current
Docker build is on security hold. A source evaluation requires a verified
patched SQLite runtime and the native setup described in
[operations](operations.md#sqlite-security-and-backup-trust).
