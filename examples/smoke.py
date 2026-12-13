"""Run against the local Compose service with a fresh bearer token on stdin."""

import asyncio
import os
import sys

import httpx2
from mcp.client import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def run() -> None:
    port = int(os.environ.get("LUKOWSKI_PROJECT_MEMORY_PORT", "8765"))
    url = f"http://127.0.0.1:{port}/mcp"
    token = sys.stdin.readline().strip()
    if not token:
        raise SystemExit("Pipe a fresh Compose token into this script.")
    async with httpx2.AsyncClient(trust_env=False) as http:
        assert (await http.post(url)).status_code == 401
        http.headers["Authorization"] = "Bearer " + token
        async with (
            streamable_http_client(url, http_client=http) as (reader, writer),
            ClientSession(reader, writer) as client,
        ):
            await client.discover()
            note = dict(
                project="demo",
                kind="decision",
                title="Storage",
                body="Use SQLite for local memory.",
                request_key="example-storage-v1",
            )
            created = await client.call_tool("knowledge_add", note)
            assert not created.is_error
            entry_id = created.structured_content["id"]
            for name, args in [
                ("knowledge_get", dict(id=entry_id)),
                ("knowledge_search", dict(query="SQLite")),
                ("project_context", {}),
            ]:
                result = await client.call_tool(name, {"project": "demo", **args})
                assert not result.is_error
                if name == "knowledge_get":
                    assert result.structured_content["body"] == note["body"]
            denied = await client.call_tool("project_context", {"project": "other"})
            assert denied.is_error
            print("Local MCP checks passed. Entry", entry_id)


if __name__ == "__main__":
    asyncio.run(run())
