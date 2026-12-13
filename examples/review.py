"""Suggest exact duplicate pairs from a trusted offline SQLite snapshot."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def duplicates(snapshot: Path, project: str):
    uri = snapshot.resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        rows = db.execute(
            """
            SELECT public_id, first_value(public_id) OVER (
                PARTITION BY kind, title, body ORDER BY id
            ) AS original
            FROM entries AS e WHERE project=?
            AND NOT EXISTS (SELECT 1 FROM entry_supersessions WHERE predecessor=e.public_id)
            ORDER BY id
            """,
            (project,),
        )
        for item, original in rows:
            if item != original:
                yield {
                    "compare": [original, item],
                    "reason": "identical active kind, title and body",
                }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("project")
    args = parser.parse_args()
    for suggestion in duplicates(args.snapshot, args.project):
        print(json.dumps(suggestion))
