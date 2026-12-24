"""Reproducible handoff between two MCP client identities."""

import asyncio
import os
import sys

import httpx2
from mcp.client import ClientSession
from mcp.client.streamable_http import streamable_http_client

from lukowski_project_memory.local import issue_token

DECISION = "Use UTC for exported timestamps so reports agree across time zones."
NOTE = dict(
    project="demo",
    kind="decision",
    title="Report timestamps",
    body=DECISION,
    request_key="reports-utc-v1",
)


async def handoff(url: str, token: str, reader: bool) -> str:
    async with httpx2.AsyncClient(trust_env=False) as http:
        if (await http.post(url)).status_code != 401:
            raise RuntimeError("Anonymous request was not rejected.")
        http.headers["Authorization"] = "Bearer " + token
        async with (
            streamable_http_client(url, http_client=http) as (receive, send),
            ClientSession(receive, send) as client,
        ):
            await client.discover()
            if not reader:
                result = await client.call_tool("knowledge_add", NOTE)
                if result.is_error:
                    raise RuntimeError("Write failed. Use a fresh demo volume and writer token.")
                print("Planner saved:", DECISION)
                return result.structured_content["id"]
            denied = await client.call_tool("project_context", {"project": "other"})
            write = await client.call_tool("knowledge_add", NOTE)
            if not denied.is_error or not write.is_error:
                raise RuntimeError("Expected project and write denials.")
            context = await client.call_tool("project_context", {"project": "demo", "query": "UTC"})
            if context.is_error:
                raise RuntimeError("Could not read demo context.")
            for entry in context.structured_content["entries"]:
                if entry["excerpt"] == DECISION:
                    print("Reviewer retrieved:", entry["excerpt"])
                    print("Denied: anonymous access, other project, reviewer write.")
                    return entry["id"]
            raise RuntimeError("Run the planner first in a fresh demo project.")


if __name__ == "__main__":
    if sys.argv[1:] not in (["plan"], ["review"]):
        raise SystemExit("Choose plan or review.")
    reader = sys.argv[1] == "review"
    origin = "http://127.0.0.1:" + os.environ.get("LUKOWSKI_PROJECT_MEMORY_PORT", "8765")
    asyncio.run(
        handoff(origin + "/mcp", issue_token(origin, "reader" if reader else "writer"), reader)
    )
