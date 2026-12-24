import json
from pathlib import Path

import pytest

from lukowski_project_memory import __main__ as cli
from lukowski_project_memory import review
from lukowski_project_memory.core.tools import Outcome, ToolFailure
from lukowski_project_memory.modules.knowledge import proposals as module
from lukowski_project_memory.modules.knowledge.module import (
    AddInput,
    ContextInput,
    GetInput,
    SearchInput,
    Store,
)
from lukowski_project_memory.modules.knowledge.proposals import DecisionError, Proposals


def entry(**changes: object) -> AddInput:
    values = dict(project="shop", kind="decision", title="Time", body="Use UTC.", request_key="utc")
    return AddInput(**{**values, **changes})


@pytest.fixture
def store(tmp_path: Path) -> Store:
    tmp_path.chmod(0o700)
    store = Store(tmp_path)
    store.initialize()
    Proposals(store).initialize()
    (tmp_path / "audit-key").write_bytes(b"k" * 32)
    (tmp_path / "audit-key").chmod(0o600)
    return store


def titles(store: Store) -> list[str]:
    return [item.title for item in store.context(ContextInput(project="shop")).entries]


def test_a_proposal_is_invisible_until_approved(store: Store) -> None:
    queue = Proposals(store)
    receipt = queue.propose(entry(), "agent")
    assert receipt.status == "pending"
    assert titles(store) == []
    assert store.search(SearchInput(project="shop", query="UTC")).entries == []
    with pytest.raises(ToolFailure):
        store.get(GetInput(project="shop", id=receipt.id))

    queue.decide(receipt.id, approve=True)
    assert store.get(GetInput(project="shop", id=receipt.id)).body == "Use UTC."
    assert store.search(SearchInput(project="shop", query="UTC")).entries[0].id == receipt.id
    assert queue.propose(entry(), "agent").status == "approved"
    with pytest.raises(DecisionError):
        queue.decide(receipt.id, approve=True)


def test_a_rejected_proposal_cannot_be_submitted_again(store: Store) -> None:
    queue = Proposals(store)
    receipt = queue.propose(entry(), "agent")
    queue.decide(receipt.id, approve=False)
    again = queue.propose(entry(request_key="new-session"), "another-agent")
    assert (again.id, again.status) == (receipt.id, "rejected")
    assert queue.pending() == [] and titles(store) == []


def test_a_replaced_decision_can_be_proposed_again(store: Store) -> None:
    queue = Proposals(store)
    first = queue.propose(entry(), "agent")
    queue.decide(first.id, approve=True)
    store.add(entry(title="Other", supersedes=first.id), "writer")
    again = queue.propose(entry(request_key="return"), "agent")
    assert again.id != first.id and again.status == "pending"


def test_changed_content_needs_a_new_key(store: Store) -> None:
    queue = Proposals(store)
    queue.propose(entry(), "agent")
    with pytest.raises(ToolFailure) as failure:
        queue.propose(entry(body="Use local time."), "agent")
    assert failure.value.code is Outcome.IDEMPOTENCY_CONFLICT


def test_replacement_applies_on_approval_and_only_once(store: Store) -> None:
    old = store.add(entry(), "writer")
    queue = Proposals(store)
    first = queue.propose(entry(title="First", request_key="a", supersedes=old.id), "agent")
    second = queue.propose(entry(title="Second", request_key="b", supersedes=old.id), "agent")
    assert titles(store) == ["Time"]
    assert queue.pending()[0].replaced_body == "Use UTC."
    queue.decide(first.id, approve=True)
    assert titles(store) == ["First"]
    with pytest.raises(DecisionError):
        queue.decide(second.id, approve=True)
    assert titles(store) == ["First"]
    queue.decide(second.id, approve=False)


def test_replacement_stays_inside_the_project(store: Store) -> None:
    other = store.add(entry(project="other"), "writer")
    with pytest.raises(ToolFailure) as failure:
        Proposals(store).propose(entry(supersedes=other.id), "agent")
    assert failure.value.code is Outcome.NOT_FOUND


def test_pending_proposals_are_bounded(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "_MAX_PENDING", 1)
    queue = Proposals(store)
    queue.propose(entry(), "agent")
    with pytest.raises(ToolFailure) as failure:
        queue.propose(entry(title="More", request_key="more"), "agent")
    assert failure.value.code is Outcome.LIMIT_EXCEEDED


def answer(monkeypatch: pytest.MonkeyPatch, *answers: str) -> None:
    replies = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    monkeypatch.setattr(review.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(review.sys.stdout, "isatty", lambda: True, raising=False)


def test_review_records_each_decision(
    store: Store, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    queue = Proposals(store)
    for name in ("Keep", "Drop", "Later"):
        queue.propose(entry(title=name, request_key=name), "agent")
    answer(monkeypatch, "yes", "a", "R", "s")
    assert cli.main(["review", "--data-dir", str(store.path.parent)]) == 0
    assert titles(store) == ["Keep"]
    assert [item.title for item in queue.pending()] == ["Later"]
    records = [
        json.loads(line) for line in (store.path.parent / "audit.jsonl").read_text().splitlines()
    ]
    assert [item["outcome"] for item in records] == ["STARTED", "APPROVED", "STARTED", "REJECTED"]
    assert "Keep" in capsys.readouterr().out


def test_review_needs_a_terminal(
    store: Store, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    receipt = Proposals(store).propose(entry(), "agent")
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("Prompted without a terminal."))
    with pytest.raises(SystemExit) as stopped:
        cli.main(["review", "--data-dir", str(store.path.parent)])
    assert stopped.value.code == 2
    assert cli.main(["review", "--list", "--data-dir", str(store.path.parent)]) == 0
    assert "Use UTC." in capsys.readouterr().out
    assert Proposals(store).pending()[0].id == receipt.id


def test_an_unavailable_audit_log_blocks_approval(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    Proposals(store).propose(entry(), "agent")
    answer(monkeypatch, "a")

    def fail(*_: object, **__: object) -> None:
        raise OSError

    monkeypatch.setattr(review.AuditLog, "write", fail)
    assert cli.main(["review", "--data-dir", str(store.path.parent)]) == 1
    assert titles(store) == []


def test_review_shows_hostile_text_literally(store: Store) -> None:
    body = "Safe\x1b[2J\r\u202e\u200b\u2028end\n[a]pprove, [r]eject"
    Proposals(store).propose(entry(body=body), "agent")
    text = review.describe(Proposals(store).pending()[0])
    assert not set("\x1b\r\u202e\u200b\u2028") & set(text)
    assert "\\x1b[2J" in text and "\n  | [a]pprove" in text


def test_review_without_memory_creates_nothing(tmp_path: Path) -> None:
    data = tmp_path / "memory"
    assert cli.main(["review", "--list", "--data-dir", str(data)]) == 2
    assert not (data / "knowledge.sqlite3").exists()
