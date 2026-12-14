"""Exercise the Glama process contract with the official MCP stdio client."""

import asyncio
import sys

from mcp.client import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

TOOLS = {"knowledge_add", "knowledge_get", "knowledge_search", "project_context"}
NOTE = {
    "project": "demo",
    "kind": "decision",
    "title": "Project time",
    "body": "Store the project timestamps in UTC.",
    "request_key": "glama-smoke",
}


async def run(command: str, args: list[str], *, modern: bool) -> None:
    async with (
        stdio_client(StdioServerParameters(command=command, args=args)) as (receive, send),
        ClientSession(receive, send, read_timeout_seconds=15) as client,
    ):
        hello = await client.discover() if modern else await client.initialize()
        if not modern:
            assert hello.server_info.name == "lukowski-project-memory"
        assert {tool.name for tool in (await client.list_tools()).tools} == TOOLS
        empty = await client.call_tool("project_context", {"project": "demo"})
        assert not empty.is_error and empty.structured_content == {"project": "demo", "entries": []}
        denied = await client.call_tool("knowledge_add", {**NOTE, "project": "other"})
        assert denied.is_error
        added = await client.call_tool("knowledge_add", NOTE)
        assert not added.is_error and added.structured_content
        entry_id = added.structured_content["id"]
        got = await client.call_tool("knowledge_get", {"project": "demo", "id": entry_id})
        assert not got.is_error and got.structured_content["body"] == NOTE["body"]
        found = await client.call_tool("knowledge_search", {"project": "demo", "query": "UTC"})
        assert not found.is_error and found.structured_content["entries"][0]["id"] == entry_id
        denied = await client.call_tool("knowledge_get", {"project": "other", "id": entry_id})
        assert denied.is_error
        print("Glama stdio checks passed:", "server/discover" if modern else "initialize")


async def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("Pass the stdio server executable followed by its arguments.")
    for modern in (False, True):
        async with asyncio.timeout(45):
            await run(sys.argv[1], sys.argv[2:], modern=modern)


if __name__ == "__main__":
    asyncio.run(main())
