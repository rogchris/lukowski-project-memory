"""Exercise the official MCP HTTP client and server with an in-process ASGI connection."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
import pytest
from mcp.client import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from lukowski_project_memory.config import Settings
from lukowski_project_memory.core.modules import Core, Module
from lukowski_project_memory.core.tools import Outcome, Tool
from lukowski_project_memory.modules.synthetic import SYNTHETIC_MODULE, AddInput, AddOutput
from lukowski_project_memory.transports.http import _transport_app

BASE_URL = "http://127.0.0.1:8765"
ARGUMENTS = {"left": 7, "right": 3}


@asynccontextmanager
async def lifespan(app: ASGIApp) -> AsyncIterator[None]:
    inbound: asyncio.Queue[Message] = asyncio.Queue()
    outbound: asyncio.Queue[Message] = asyncio.Queue()
    task = asyncio.create_task(app({"type": "lifespan", "state": {}}, inbound.get, outbound.put))
    try:
        await inbound.put({"type": "lifespan.startup"})
        assert (await outbound.get())["type"] == "lifespan.startup.complete"
        try:
            yield
        finally:
            await inbound.put({"type": "lifespan.shutdown"})
            assert (await outbound.get())["type"] == "lifespan.shutdown.complete"
    finally:
        if not task.done():
            # After shutdown.complete the ASGI task should exit normally.
            await asyncio.wait({task}, timeout=1)
        if not task.done():
            task.cancel()
        await task


@asynccontextmanager
async def session(client: httpx2.AsyncClient) -> AsyncIterator[ClientSession]:
    async with (
        streamable_http_client(f"{BASE_URL}/mcp", http_client=client) as (reader, writer),
        ClientSession(reader, writer, read_timeout_seconds=3) as active,
    ):
        yield active


@pytest.mark.parametrize("revision", ["2026-07-28", "2025-11-25"])
def test_negotiate_list_call_and_reject_invalid_arguments(revision: str) -> None:
    async def run() -> None:
        app = _transport_app(Core([SYNTHETIC_MODULE], ("synthetic",)), Settings())
        async with (
            lifespan(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app)) as client,
            session(client) as mcp,
        ):
            if revision == "2026-07-28":
                assert revision in (await mcp.discover()).supported_versions
            else:
                assert (await mcp.initialize()).server_info.name == "lukowski-project-memory"
            assert mcp.protocol_version == revision
            listed = (await mcp.list_tools()).tools
            assert [tool.name for tool in listed] == ["synthetic_add"]
            assert listed[0].input_schema["required"] == ["left", "right"]
            assert listed[0].output_schema is not None
            result = await mcp.call_tool("synthetic_add", ARGUMENTS)
            assert not result.is_error
            assert result.structured_content == {"total": 10}
            for invalid in (
                {"left": "synthetic-private-value", "right": 3},
                {"left": "7", "right": 3},
                {"left": 1001, "right": 3},
                {**ARGUMENTS, "extra": 1},
                {},
            ):
                declined = await mcp.call_tool("synthetic_add", invalid)
                assert declined.is_error
                assert declined.content[0].text == "INVALID_ARGUMENTS"
            unknown = await mcp.call_tool("synthetic-private-name", ARGUMENTS)
            assert unknown.is_error
            assert unknown.content[0].text == "UNKNOWN_TOOL"

    asyncio.run(asyncio.wait_for(run(), 8))


def test_disabled_module_is_not_available_over_mcp() -> None:
    async def run() -> None:
        app = _transport_app(Core([SYNTHETIC_MODULE]), Settings())
        async with (
            lifespan(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app)) as client,
            session(client) as mcp,
        ):
            await mcp.discover()
            assert (await mcp.list_tools()).tools == []
            result = await mcp.call_tool("synthetic_add", ARGUMENTS)
            assert result.is_error
            assert result.content[0].text == "UNKNOWN_TOOL"

    asyncio.run(asyncio.wait_for(run(), 8))


def test_health_tracks_lifecycle_and_headers_are_guarded() -> None:
    async def run() -> None:
        app = _transport_app(Core([SYNTHETIC_MODULE]), Settings())
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url=BASE_URL
        ) as client:
            response = await client.get("/health/live")
            assert response.status_code == 200 and response.json() == {"status": "live"}
            before = await client.get("/health/ready")
            assert before.status_code == 503 and before.json() == {"status": "unavailable"}
            async with lifespan(app):
                ready = await client.get("/health/ready")
                assert ready.status_code == 200 and ready.json() == {"status": "ready"}
                assert (
                    await client.get("/health/live", headers={"Host": "foreign.invalid"})
                ).status_code == 421
                preflight = await client.post("/mcp", headers={"Origin": "https://foreign.invalid"})
                assert preflight.status_code == 403
                duplicate = await client.get(
                    "/health/live",
                    headers=[("Host", "127.0.0.1:8765"), ("Host", "foreign.invalid")],
                )
                assert duplicate.status_code == 421
                oversized = await client.post("/mcp", content=b"x" * (64 * 1024 + 1))
                assert oversized.status_code == 413
                modern_get = await client.get(
                    "/mcp", headers={"MCP-Protocol-Version": "2026-07-28"}
                )
                assert modern_get.status_code == 405
                assert modern_get.headers["allow"] == "POST"
            assert (await client.get("/health/ready")).status_code == 503

    asyncio.run(asyncio.wait_for(run(), 8))


def test_parallel_calls_timeout_and_failures_are_safe() -> None:
    async def run() -> None:
        started = 0
        joint = asyncio.Event()
        stopped = asyncio.Event()

        async def parallel(payload: AddInput) -> AddOutput:
            nonlocal started
            started += 1
            if started == 2:
                joint.set()
            await joint.wait()
            return AddOutput(total=payload.left + payload.right)

        async def stall(_: AddInput) -> AddOutput:
            try:
                await asyncio.Future()
            finally:
                stopped.set()

        async def fail(_: AddInput) -> AddOutput:
            raise RuntimeError("synthetic-private-exception")

        async def malformed(_: AddInput) -> AddOutput:
            return AddOutput.model_construct(total="synthetic-private-result")

        @asynccontextmanager
        async def open_module() -> AsyncIterator[list[Tool[AddInput, AddOutput]]]:
            yield [
                Tool("parallel", "Synthetic parallel tool.", AddInput, AddOutput, parallel),
                Tool("stall", "Synthetic timeout tool.", AddInput, AddOutput, stall),
                Tool("fail", "Synthetic failure tool.", AddInput, AddOutput, fail),
                Tool("malformed", "Synthetic invalid result.", AddInput, AddOutput, malformed),
            ]

        core = Core([Module("test", open_module)], ("test",), tool_timeout=0.5)
        app = _transport_app(core, Settings())
        async with (
            lifespan(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app)) as client,
            session(client) as mcp,
        ):
            await mcp.discover()
            calls = await asyncio.gather(
                mcp.call_tool("parallel", ARGUMENTS),
                mcp.call_tool("parallel", {"left": -2, "right": 3}),
            )
            assert [call.structured_content for call in calls] == [{"total": 10}, {"total": 1}]
            for name, code in (
                ("stall", "TIMEOUT"),
                ("fail", "TOOL_FAILED"),
                ("malformed", "INVALID_RESULT"),
            ):
                error = await mcp.call_tool(name, ARGUMENTS)
                assert error.is_error
                assert error.content[0].text == code
                assert error.structured_content is None
            assert stopped.is_set()
            assert len((await mcp.list_tools()).tools) == 4

    asyncio.run(asyncio.wait_for(run(), 8))


def test_modern_http_disconnect_cancels_the_tool() -> None:
    async def run() -> None:
        started = asyncio.Event()
        stopped = asyncio.Event()
        outcomes: list[Outcome] = []

        async def stall(_: AddInput) -> AddOutput:
            started.set()
            try:
                await asyncio.Future()
            finally:
                stopped.set()

        @asynccontextmanager
        async def open_module() -> AsyncIterator[list[Tool[AddInput, AddOutput]]]:
            yield [Tool("stall", "Synthetic cancellable tool.", AddInput, AddOutput, stall)]

        core = Core(
            [Module("test", open_module)],
            ("test",),
            tool_timeout=20,
            on_outcome=lambda _context, _name, outcome: outcomes.append(outcome),
        )
        app = _transport_app(core, Settings())

        simulate_disconnect = False

        async def disconnecting_app(scope: Scope, receive: Receive, send: Send) -> None:
            if not simulate_disconnect:
                await app(scope, receive, send)
                return

            body_done = False
            response_started = False

            async def controlled_receive() -> Message:
                nonlocal body_done
                if body_done:
                    await started.wait()
                    return {"type": "http.disconnect"}
                message = await receive()
                body_done = not message.get("more_body", False)
                return message

            async def tracked_send(message: Message) -> None:
                nonlocal response_started
                if message["type"] == "http.response.start":
                    response_started = True
                await send(message)

            await app(scope, controlled_receive, tracked_send)
            if not response_started:
                # The ASGI test client requires a response even though the real
                # client would already have closed the connection.
                await send({"type": "http.response.start", "status": 499, "headers": []})
                await send({"type": "http.response.body", "body": b""})

        async with (
            lifespan(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=disconnecting_app)) as client,
            session(client) as mcp,
        ):
            await mcp.discover()
            simulate_disconnect = True
            with pytest.raises(MCPError):
                await mcp.call_tool("stall", ARGUMENTS)
            assert stopped.is_set()
            assert outcomes == [Outcome.CANCELLED]

    asyncio.run(asyncio.wait_for(run(), 8))
