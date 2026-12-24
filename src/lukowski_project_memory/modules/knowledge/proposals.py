"""Entries suggested by agents that take effect once a person approves them."""

import sqlite3
import unicodedata
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from lukowski_project_memory.core.tools import Outcome, ToolFailure

from .module import AddInput, Receipt, Store

_MAX_PENDING = 100

_SCHEMA = """
CREATE TABLE IF NOT EXISTS proposals (
    id INTEGER PRIMARY KEY,
    public_id TEXT NOT NULL UNIQUE,
    project TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    origin TEXT NOT NULL,
    created_at TEXT NOT NULL,
    request_key TEXT NOT NULL,
    supersedes TEXT REFERENCES entries(public_id),
    state TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'approved', 'rejected')),
    decided_at TEXT,
    UNIQUE(project, origin, request_key)
)
"""

_ACTIVE = """
SELECT * FROM entries AS e
WHERE e.project = ? AND e.public_id = ?
  AND NOT EXISTS (SELECT 1 FROM entry_supersessions WHERE predecessor = e.public_id)
"""


class ProposalReceipt(Receipt):
    status: Literal["pending", "approved", "rejected"]


@dataclass(frozen=True)
class Proposal:
    id: str
    project: str
    kind: str
    title: str
    body: str
    created_at: str
    supersedes: str | None
    replaced_title: str | None
    replaced_body: str | None


class DecisionError(Exception):
    """The proposal cannot be decided in its current state."""


def _receipt(row: sqlite3.Row) -> ProposalReceipt:
    return ProposalReceipt(
        id=row["public_id"],
        origin=row["origin"],
        created_at=row["created_at"],
        status=row["state"],
    )


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class Proposals:
    def __init__(self, store: Store) -> None:
        self._store = store

    def initialize(self) -> None:
        with closing(self._store.connect()) as db:
            db.execute(_SCHEMA)

    def propose(self, data: AddInput, origin: str) -> ProposalReceipt:
        content = (
            data.kind,
            unicodedata.normalize("NFC", data.title),
            unicodedata.normalize("NFC", data.body),
            data.supersedes,
        )
        with closing(self._store.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM proposals WHERE project = ? AND origin = ? AND request_key = ?",
                (data.project, origin, data.request_key),
            ).fetchone()
            if row is not None:
                if (row["kind"], row["title"], row["body"], row["supersedes"]) != content:
                    raise ToolFailure(Outcome.IDEMPOTENCY_CONFLICT)
                return _receipt(row)
            # A new session has no memory of its earlier key. Report the existing decision.
            row = db.execute(
                """
                SELECT * FROM proposals AS p
                WHERE project = ? AND kind = ? AND title = ? AND body = ? AND supersedes IS ?
                  AND NOT EXISTS (
                      SELECT 1 FROM entry_supersessions WHERE predecessor = p.public_id
                  )
                ORDER BY id DESC LIMIT 1
                """,
                (data.project, *content),
            ).fetchone()
            if row is not None:
                return _receipt(row)
            if (
                data.supersedes is not None
                and db.execute(_ACTIVE, (data.project, data.supersedes)).fetchone() is None
            ):
                raise ToolFailure(Outcome.NOT_FOUND)
            pending = db.execute(
                "SELECT count(*) FROM proposals WHERE project = ? AND state = 'pending'",
                (data.project,),
            ).fetchone()[0]
            if pending >= _MAX_PENDING:
                raise ToolFailure(Outcome.LIMIT_EXCEEDED)
            public_id = uuid4().hex
            db.execute(
                """
                INSERT INTO proposals(
                    kind, title, body, supersedes, public_id, project, origin, created_at,
                    request_key
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*content, public_id, data.project, origin, _now(), data.request_key),
            )
            return _receipt(
                db.execute("SELECT * FROM proposals WHERE public_id = ?", (public_id,)).fetchone()
            )

    def pending(self, project: str | None = None) -> list[Proposal]:
        with closing(self._store.connect()) as db:
            rows = db.execute(
                """
                SELECT p.public_id AS id, p.project, p.kind, p.title, p.body, p.created_at,
                       p.supersedes, e.title AS replaced_title, e.body AS replaced_body
                FROM proposals AS p LEFT JOIN entries AS e ON e.public_id = p.supersedes
                WHERE p.state = 'pending' AND (? IS NULL OR p.project = ?)
                ORDER BY p.id
                """,
                (project, project),
            )
            return [Proposal(**dict(row)) for row in rows]

    def decide(self, public_id: str, *, approve: bool) -> None:
        with closing(self._store.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM proposals WHERE public_id = ? AND state = 'pending'", (public_id,)
            ).fetchone()
            if row is None:
                raise DecisionError("This proposal was already decided.")
            if approve:
                if (
                    row["supersedes"] is not None
                    and db.execute(_ACTIVE, (row["project"], row["supersedes"])).fetchone() is None
                ):
                    raise DecisionError("The entry it replaces has changed since. Reject it.")
                db.execute(
                    """
                    INSERT INTO entries(
                        public_id, project, kind, title, body, origin, created_at, request_key
                    )
                    SELECT public_id, project, kind, title, body, origin, created_at, request_key
                    FROM proposals WHERE public_id = ?
                    """,
                    (public_id,),
                )
                if row["supersedes"] is not None:
                    db.execute(
                        "INSERT INTO entry_supersessions(predecessor, successor) VALUES (?, ?)",
                        (row["supersedes"], public_id),
                    )
            db.execute(
                "UPDATE proposals SET state = ?, decided_at = ? WHERE public_id = ?",
                ("approved" if approve else "rejected", _now(), public_id),
            )
