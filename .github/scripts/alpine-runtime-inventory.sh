#!/bin/sh
set -eu

apk --no-network --repositories-file /dev/null info -v | LC_ALL=C sort
python - <<'PY'
import hashlib
import importlib.metadata
import pathlib
import sqlite3

with sqlite3.connect(":memory:") as db:
    db.execute("CREATE VIRTUAL TABLE probe USING fts5(body)")
    print("sqlite", sqlite3.sqlite_version, db.execute("select sqlite_source_id()").fetchone()[0])
for package in sorted(importlib.metadata.distributions(), key=lambda item: item.name.lower()):
    print("wheel", package.name, package.version)
    for file in sorted(package.files or []):
        if ".so" in file.name:
            path = pathlib.Path(package.locate_file(file))
            with path.open("rb") as binary:
                print("native", file, hashlib.file_digest(binary, "sha256").hexdigest())
PY
