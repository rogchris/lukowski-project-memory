"""Check persistence and read-only access across separate stdio processes."""

import asyncio
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp.client import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

NOTE = {
    "project": "shop",
    "kind": "decision",
    "title": "Export timestamps",
    "body": "Use UTC so reports agree across time zones.",
    "request_key": "stdio-smoke",
}
READS = {"knowledge_get", "knowledge_search", "project_context"}


@asynccontextmanager
async def connect(command: str, args: list[str], data: Path, *flags: str):
    server = StdioServerParameters(
        command=command,
        args=[*args, "--stdio", "--project", "shop", "--data-dir", str(data), *flags],
    )
    async with (
        stdio_client(server) as (receive, send),
        ClientSession(receive, send, read_timeout_seconds=30) as client,
    ):
        hello = await client.initialize()
        assert hello.instructions and "shop" in hello.instructions
        yield client


async def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("Pass the server executable, optionally followed by its arguments.")
    command, args = sys.argv[1], sys.argv[2:]
    with TemporaryDirectory(prefix="lpm-smoke-") as work:
        data = Path(work) / "memory"

        async def save() -> str:
            async with connect(command, args, data) as writer:
                saved = await writer.call_tool("knowledge_add", NOTE)
                assert not saved.is_error and saved.structured_content
                denied = await writer.call_tool("knowledge_add", {**NOTE, "project": "other"})
                assert denied.is_error
                return saved.structured_content["id"]

        # Two clients may start together on an empty directory. The retry key deduplicates.
        async with asyncio.timeout(60):
            ids = await asyncio.gather(save(), save())
        assert ids[0] == ids[1]
        print("Writer saved:", NOTE["body"])

        async with asyncio.timeout(60), connect(command, args, data, "--read-only") as reader:
            assert {tool.name for tool in (await reader.list_tools()).tools} == READS
            found = await reader.call_tool("project_context", {"project": "shop"})
            assert not found.is_error and found.structured_content
            assert [entry["id"] for entry in found.structured_content["entries"]] == [ids[0]]
            print("Reviewer retrieved:", found.structured_content["entries"][0]["excerpt"])
            denied = await reader.call_tool(
                "knowledge_add", {**NOTE, "body": "Use local time.", "request_key": "tamper"}
            )
            assert denied.is_error
            unknown = await reader.call_tool("project_context", {"project": "other"})
            assert unknown.is_error
            print("Denied: reviewer write, other project.")


if __name__ == "__main__":
    asyncio.run(main())
