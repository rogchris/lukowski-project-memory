# Optional duplicate review

A retry key protects against replay by one origin. Two clients with different
keys can independently record the same decision. Repeated entries then occupy
limited project context slots. This is the narrow part of memory consolidation
that can be verified without a model.

Create a standalone, trusted SQLite snapshot with deploy/knowledge-backup.py
as described in [operations](operations.md). Run with Python 3.12 and a patched SQLite.

```sh
python examples/review.py /private/staging/snapshot.sqlite3 demo
```

The operator tool opens the snapshot read-only and immutable. Never pass a
live database or an untrusted file. It groups active records within the
specified project by exact kind, title and body. Each JSON line gives two IDs
and a reason. No output means no matching pairs. Look up both records through
knowledge_get before deciding whether any new correction is appropriate.

This is a dry run with no apply command, scheduler, model call, report file or
cross-project comparison. The operator already has filesystem access, so this
is separate from MCP authorization. Protect the output. The database may use
temporary sorting space. The cost grows with project size.

We deliberately preserve punctuation and case. A broad normalization could
collapse C++ and C#. Similarity, alleged contradictions and source age require
judgment. No automatic merging, deletion or provider integration is planned.
See tests/unit/test_review.py for same-project duplicates, a different project,
a superseded record and byte-for-byte snapshot preservation.
