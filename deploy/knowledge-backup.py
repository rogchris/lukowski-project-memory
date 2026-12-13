"""Create a checked, private SQLite snapshot."""

import argparse
import os
import sqlite3
import stat
import tempfile
from contextlib import closing
from pathlib import Path
from time import monotonic


def _private(path: Path, expected_type: int) -> None:
    mode = path.lstat().st_mode
    if stat.S_IFMT(mode) != expected_type or mode & 0o077:
        raise ValueError("Invalid snapshot path permissions.")


def backup(source: Path, target: Path) -> None:
    _private(source.parent, stat.S_IFDIR)
    _private(source, stat.S_IFREG)
    _private(target.parent, stat.S_IFDIR)
    if source.parent.resolve() == target.parent.resolve():
        raise ValueError("Snapshot requires a separate private directory.")

    deadline = monotonic() + 60

    def progress(_status: int, _remaining: int, _total: int) -> None:
        if monotonic() >= deadline:
            raise TimeoutError("SQLite backup deadline exceeded.")

    with tempfile.TemporaryDirectory(prefix=".knowledge-", dir=target.parent) as work:
        snapshot = Path(work) / "snapshot.sqlite3"
        with (
            closing(sqlite3.connect(f"{source.absolute().as_uri()}?mode=ro", uri=True)) as live,
            closing(sqlite3.connect(snapshot)) as saved,
        ):
            snapshot.chmod(0o600)
            live.backup(saved, pages=64, progress=progress, sleep=0.1)
            saved.set_progress_handler(lambda: monotonic() >= deadline, 1000)
            if saved.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Invalid SQLite snapshot.")
            # Rank 1 also compares FTS content against the entries table.
            with saved:
                saved.execute(
                    "INSERT INTO entry_search(entry_search, rank) VALUES('integrity-check', 1)"
                )
        with snapshot.open("rb") as file:
            os.fsync(file.fileno())
        os.link(snapshot, target)
        fd = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument(
        "target", type=Path, help="New snapshot file in a private staging directory"
    )
    args = parser.parse_args()
    try:
        backup(args.source, args.target)
    except (OSError, sqlite3.Error, ValueError):
        parser.exit(
            1, "Knowledge snapshot failed. Check paths, permissions and SQLite integrity.\n"
        )


if __name__ == "__main__":
    main()
