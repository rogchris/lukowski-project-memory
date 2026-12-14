"""Check the standalone online backup without shelling out."""

import runpy
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from lukowski_project_memory.modules.knowledge.module import AddInput, SearchInput, Store

BACKUP = Path(__file__).resolve().parents[2] / "deploy" / "knowledge-backup.py"


def test_online_snapshot_keeps_committed_wal_data_and_is_immutable(tmp_path: Path) -> None:
    backup = runpy.run_path(str(BACKUP))["backup"]
    live, staging = tmp_path / "live", tmp_path / "staging"
    live.mkdir(mode=0o700)
    staging.mkdir(mode=0o700)
    store = Store(live)
    store.initialize()
    target = staging / store.path.name
    original = AddInput(
        project="demo", kind="decision", title="Büro", body="Synthetisch", request_key="first"
    )

    with closing(sqlite3.connect(store.path)) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("BEGIN")
        writer.execute("SELECT id FROM entries").fetchall()
        receipt = store.add(original, "synthetic-author")
        assert store.path.with_suffix(".sqlite3-wal").stat().st_size > 0
        backup(store.path, target)
        assert target.stat().st_mode & 0o777 == 0o600
        store.add(original.model_copy(update={"request_key": "later"}), "synthetic-author")
        with pytest.raises(FileExistsError):
            backup(store.path, target)

    restored = Store(staging)
    restored.initialize()
    result = restored.search(SearchInput(project="demo", query="Buro"))
    assert [entry.id for entry in result.entries] == [receipt.id]
    assert restored.add(original, "synthetic-author") == receipt


def test_snapshot_rejects_nonprivate_destination_or_invalid_fts(tmp_path: Path) -> None:
    backup = runpy.run_path(str(BACKUP))["backup"]
    live, staging = tmp_path / "live", tmp_path / "staging"
    live.mkdir(mode=0o700)
    staging.mkdir()
    staging.chmod(0o755)
    store = Store(live)
    store.initialize()
    target = staging / store.path.name
    with pytest.raises(ValueError):
        backup(store.path, target)
    staging.chmod(0o700)
    store.add(
        AddInput(project="demo", kind="knowledge", title="Test", body="Text", request_key="one"),
        "synthetic-author",
    )
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("UPDATE entries SET body = 'FTS differs'")
    with pytest.raises(sqlite3.DatabaseError):
        backup(store.path, target)
    assert not target.exists()


def test_snapshot_preserves_fts_results_across_many_committed_writes(tmp_path: Path) -> None:
    backup = runpy.run_path(str(BACKUP))["backup"]
    live, staging = tmp_path / "live", tmp_path / "staging"
    live.mkdir(mode=0o700)
    staging.mkdir(mode=0o700)
    store = Store(live)
    store.initialize()
    expected = []
    for index in range(64):
        receipt = store.add(
            AddInput(
                project="demo",
                kind="knowledge",
                title=f"Record {index}",
                body=("Routine synthetic indexed text. " * 44) + f" lookup{index}",
                request_key=f"record-{index}",
            ),
            "synthetic-author",
        )
        expected.append(receipt.id)

    backup(store.path, staging / store.path.name)
    restored = Store(staging)
    restored.initialize()
    for index in (0, 17, 42, 63):
        result = restored.search(SearchInput(project="demo", query=f"lookup{index}"))
        assert [entry.id for entry in result.entries] == [expected[index]]
