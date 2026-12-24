"""Check that a proposal takes effect only after a person approves it in a terminal."""

import asyncio
import os
import pty
import subprocess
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
    "request_key": "approval-smoke",
}
CONTEXT = {"project": "shop"}


@asynccontextmanager
async def connect(command: str, data: Path, flag: str):
    args = ["--stdio", "--project", "shop", "--data-dir", str(data), flag]
    async with (
        stdio_client(StdioServerParameters(command=command, args=args)) as (receive, send),
        ClientSession(receive, send, read_timeout_seconds=30) as client,
    ):
        await client.initialize()
        yield client


async def entries(command: str, data: Path) -> list[dict]:
    async with connect(command, data, "--read-only") as reader:
        result = await reader.call_tool("project_context", CONTEXT)
        assert not result.is_error and result.structured_content
        return result.structured_content["entries"]


def approve(command: str, data: Path) -> None:
    review = [command, "review", "--data-dir", str(data)]
    refused = subprocess.run(review, input="a\n", text=True, capture_output=True, timeout=30)
    assert refused.returncode == 2, "The review must refuse a pipe."
    person, terminal = pty.openpty()
    with subprocess.Popen(review, stdin=terminal, stdout=terminal, stderr=terminal) as process:
        os.close(terminal)
        os.write(person, b"a\n")
        assert process.wait(timeout=30) == 0
    os.close(person)


async def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Pass the installed server executable.")
    command = sys.argv[1]
    async with asyncio.timeout(120):
        with TemporaryDirectory(prefix="lpm-approval-") as work:
            data = Path(work) / "memory"
            async with connect(command, data, "--propose") as agent:
                tools = {tool.name for tool in (await agent.list_tools()).tools}
                assert "knowledge_propose" in tools and "knowledge_add" not in tools
                assert (await agent.call_tool("knowledge_add", NOTE)).is_error
                proposed = await agent.call_tool("knowledge_propose", NOTE)
                assert not proposed.is_error and proposed.structured_content
                assert proposed.structured_content["status"] == "pending"
            print("Agent proposed:", NOTE["body"])
            assert await entries(command, data) == []
            print("Reviewer sees nothing before approval.")
            await asyncio.to_thread(approve, command, data)
            assert [entry["id"] for entry in await entries(command, data)] == [
                proposed.structured_content["id"]
            ]
            print("Reviewer sees the decision after approval.")


if __name__ == "__main__":
    asyncio.run(main())
