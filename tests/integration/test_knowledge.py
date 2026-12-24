"""Knowledge runs in the standard suite with synthetic data and no sockets."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

import httpx2
import pytest
from mcp.client import ClientSession
from mcp.client.streamable_http import streamable_http_client
from test_security import ORIGIN, RESOURCE, SyntheticIssuer
from test_streamable_http import lifespan

from lukowski_project_memory.config import ConfigurationError, Settings
from lukowski_project_memory.core.tools import Outcome, ToolFailure
from lukowski_project_memory.modules.knowledge.module import (
    KNOWLEDGE_SCOPES,
    AddInput,
    ContextInput,
    GetInput,
    SearchInput,
    Store,
    make_knowledge_module,
)
from lukowski_project_memory.security.runtime import Security, request_origin
from lukowski_project_memory.transports.http import make_http_app

NOTE = {
    "project": "demo",
    "kind": "decision",
    "title": "C++17 für das Büro",
    "body": "PostgreSQL JSONB, C++ und CI/CD geprüft.",
    "request_key": "decision-1",
}


def test_persistence_search_bounds_and_concurrent_retries(tmp_path: Path) -> None:
    async def run() -> None:
        tmp_path.chmod(0o700)
        store = Store(tmp_path)
        store.initialize()
        data = AddInput(**NOTE)
        created = await asyncio.gather(
            *(asyncio.to_thread(store.add, data, "synthetic-author") for _ in range(4))
        )
        assert all(receipt == created[0] for receipt in created)
        assert store.path.stat().st_mode & 0o777 == 0o600
        with pytest.raises(ToolFailure) as conflict:
            store.add(AddInput(**{**NOTE, "body": "Abweichung"}), "synthetic-author")
        assert conflict.value.code is Outcome.IDEMPOTENCY_CONFLICT
        store.add(data, "other-author")
        store.add(AddInput(**{**NOTE, "project": "other"}), "synthetic-author")
        for index in range(8):
            store.add(
                AddInput(
                    project="demo",
                    kind="progress",
                    title=f"Schritt {index}",
                    body="ä" * 2000,
                    request_key=f"progress-{index}",
                ),
                "synthetic-author",
            )
        reopened = Store(tmp_path)
        reopened.initialize()
        for query in ("Bu\u0308ro", "BURO JSONB", "CI/CD", "C++17", "C++"):
            matches = reopened.search(SearchInput(project="demo", query=query))
            assert len(matches.entries) == 2
            assert created[0].id in {entry.id for entry in matches.entries}
        assert not reopened.search(SearchInput(project="demo", query='"Büro" OR 999*')).entries
        assert not reopened.search(SearchInput(project="demo", query="C#")).entries
        with pytest.raises(ToolFailure) as invalid:
            reopened.search(SearchInput(project="demo", query="*"))
        assert invalid.value.code is Outcome.INVALID_ARGUMENTS
        context = reopened.context(ContextInput(project="demo", query="JSONB"))
        assert [entry.kind for entry in context.entries] == [
            "decision",
            "decision",
            "progress",
            "progress",
        ]
        assert [entry.title for entry in context.entries[-2:]] == ["Schritt 7", "Schritt 6"]
        assert all(entry.truncated and len(entry.excerpt) == 360 for entry in context.entries[-2:])

    asyncio.run(asyncio.wait_for(run(), 5))


def test_search_finds_words_with_leading_symbols(tmp_path: Path) -> None:
    tmp_path.chmod(0o700)
    store = Store(tmp_path)
    store.initialize()
    body = "Fixes #42 for #release, call +49."
    store.add(AddInput(**{**NOTE, "title": "Symbols", "body": body}), "synthetic-author")
    for query in ("#42", "42", "#release", "release", "+49", "49", "fixes #42"):
        assert len(store.search(SearchInput(project="demo", query=query)).entries) == 1, query
    assert not store.search(SearchInput(project="demo", query="4")).entries


def test_store_rejects_nonprivate_or_linked_database(tmp_path: Path) -> None:
    store = Store(tmp_path)
    tmp_path.chmod(0o755)
    with pytest.raises(ConfigurationError):
        store.initialize()
    tmp_path.chmod(0o700)
    target = tmp_path / "target"
    target.write_bytes(b"untouched")
    store.path.symlink_to(target)
    with pytest.raises(ConfigurationError):
        store.initialize()
    assert target.read_bytes() == b"untouched"


def test_full_entry_and_append_only_supersession(tmp_path: Path) -> None:
    store = Store(tmp_path)
    store.initialize()

    def add(**changes):
        return store.add(AddInput(**(NOTE | changes)), "synthetic-author")

    def get(project, entry_id):
        return store.get(GetInput(project=project, id=entry_id))

    body = "Original " * 150 + "final marker"
    old = add(body=body)
    assert get("demo", old.id).body == body
    assert get("demo", old.id).untrusted is True
    for project, entry_id in (("other", old.id), ("demo", "0" * 32)):
        with pytest.raises(ToolFailure) as missing:
            get(project, entry_id)
        assert missing.value.code is Outcome.UNKNOWN_TOOL
        with pytest.raises(ToolFailure) as invalid:
            add(project=project, request_key="invalid", supersedes=entry_id)
        assert invalid.value.code is Outcome.NOT_FOUND
    replacement = {"request_key": "replacement", "supersedes": old.id}
    new = add(**replacement)
    assert add(**replacement) == new
    with pytest.raises(ToolFailure) as conflict:
        add(request_key="replacement")
    assert conflict.value.code is Outcome.IDEMPOTENCY_CONFLICT
    with pytest.raises(ToolFailure) as double:
        add(request_key="double", supersedes=old.id)
    assert double.value.code is Outcome.NOT_FOUND
    assert get("demo", old.id).body == body
    assert get("demo", old.id).superseded_by == new.id
    assert get("demo", new.id).supersedes == old.id
    assert (
        store.search(SearchInput(project="demo", query="final marker")).entries[0].superseded_by
        == new.id
    )
    for index in range(7):
        add(kind="knowledge", title=f"Knowledge {index}", request_key=f"knowledge-{index}")
    context = store.context(ContextInput(project="demo", query="final marker"))
    assert [entry.title for entry in context.entries if entry.kind == "knowledge"] == [
        f"Knowledge {index}" for index in range(6, 1, -1)
    ]
    assert old.id not in {entry.id for entry in context.entries}


def test_project_grants_metadata_and_retry_after_failed_outcome_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    issuer = SyntheticIssuer(tmp_path)
    issuer.write(
        "grants.json",
        [
            {
                "subject": "synthetic-subject",
                "client_id": "synthetic-client",
                "tools": list(KNOWLEDGE_SCOPES),
                "objects": {
                    "knowledge_add": ["demo"],
                    "knowledge_search": ["demo", "read-only"],
                    "knowledge_get": ["demo", "read-only"],
                    "project_context": ["demo", "read-only"],
                },
            }
        ],
    )
    module = make_knowledge_module(tmp_path, origin=request_origin)
    original = Security.observe
    fail_outcome = True

    def observe(self, context, tool, outcome):
        nonlocal fail_outcome
        if outcome is Outcome.OK and tool == "knowledge_add" and fail_outcome:
            fail_outcome = False
            raise OSError("synthetic audit failure")
        original(self, context, tool, outcome)

    monkeypatch.setattr(Security, "observe", observe)

    @asynccontextmanager
    async def connect(scope: str, *, enabled: bool = True):
        settings = Settings(
            enabled_modules=("knowledge",) if enabled else (),
            security_file=str(issuer.file("security.json")),
            knowledge_dir=str(tmp_path),
        )
        app = make_http_app([module], settings, KNOWLEDGE_SCOPES)
        async with (
            lifespan(app),
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url=ORIGIN,
                headers={"Authorization": f"Bearer {issuer.token(scope=scope)}"},
            ) as http,
            streamable_http_client(RESOURCE, http_client=http) as (reader, writer),
            ClientSession(reader, writer, read_timeout_seconds=2) as client,
        ):
            await client.discover()
            yield client

    async def run() -> None:
        async with connect("knowledge.read knowledge.write", enabled=False) as client:
            assert not (await client.list_tools()).tools
            assert (await client.call_tool("knowledge_add", NOTE)).is_error
            assert not Store(tmp_path).path.exists()
        async with connect("knowledge.read") as client:
            assert {tool.name for tool in (await client.list_tools()).tools} == {
                "knowledge_search",
                "knowledge_get",
                "project_context",
            }
            assert (await client.call_tool("knowledge_add", NOTE)).is_error
        async with connect("knowledge.read knowledge.write") as client:
            tools = {tool.name: tool.annotations for tool in (await client.list_tools()).tools}
            add = tools["knowledge_add"]
            assert add.read_only_hint is False and add.destructive_hint is False
            assert add.idempotent_hint is True and add.open_world_hint is False
            assert tools["project_context"].read_only_hint is True
            for tool, args in (
                ("knowledge_add", {**NOTE, "project": "read-only"}),
                ("project_context", {"project": "private"}),
                ("knowledge_search", {"project": "private", "query": "Büro"}),
            ):
                denied = await client.call_tool(tool, args)
                assert denied.is_error and denied.content[0].text == "UNKNOWN_TOOL"
            forged = await client.call_tool("knowledge_add", {**NOTE, "origin": "forged"})
            assert forged.is_error and forged.content[0].text == "INVALID_ARGUMENTS"
            failed = await client.call_tool("knowledge_add", NOTE)
            assert failed.is_error and failed.content[0].text == "TOOL_FAILED"
            retry = await client.call_tool("knowledge_add", NOTE)
            context = await client.call_tool("project_context", {"project": "demo"})
            entries = context.structured_content["entries"]
            assert len(entries) == 1
            assert entries[0]["untrusted"] is True
            assert entries[0]["id"] == retry.structured_content["id"]
            assert retry.structured_content["created_at"].endswith("+00:00")
            assert len(retry.structured_content["origin"]) == 64
            entry_id = retry.structured_content["id"]
            got = await client.call_tool("knowledge_get", {"project": "demo", "id": entry_id})
            assert got.structured_content["body"] == NOTE["body"]
            assert got.structured_content["untrusted"] is True
            for project, missing_id in (("private", entry_id), ("demo", "0" * 32)):
                denied = await client.call_tool(
                    "knowledge_get", {"project": project, "id": missing_id}
                )
                assert denied.is_error and denied.content[0].text == "UNKNOWN_TOOL"
        audit = issuer.file("audit.jsonl").read_text()
        assert NOTE["title"] not in audit and NOTE["body"] not in audit
        assert "knowledge_get" in audit

    asyncio.run(asyncio.wait_for(run(), 5))
