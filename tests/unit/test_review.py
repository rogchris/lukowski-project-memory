import runpy
from pathlib import Path

from lukowski_project_memory.modules.knowledge.module import AddInput, Store


def test_snapshot_review_is_scoped_exact_and_read_only(tmp_path):
    tmp_path.chmod(0o700)
    db = Store(tmp_path)
    db.initialize()

    def save(key, project="demo", body="C++", supersedes=None):
        return db.add(
            AddInput(
                project=project,
                kind="knowledge",
                title="Language",
                body=body,
                request_key=key,
                supersedes=supersedes,
            ),
            "example",
        ).id

    first = save("a")
    second = save("b")
    save("c", "other")
    save("d", body="C#")
    old = save("e")
    save("f", body="Rust", supersedes=old)
    review = runpy.run_path(str(Path(__file__).parents[2] / "examples/review.py"))["duplicates"]
    before = db.path.read_bytes()
    assert [row["compare"] for row in review(db.path, "demo")] == [[first, second]]
    assert list(review(db.path, "other")) == []
    assert db.path.read_bytes() == before
