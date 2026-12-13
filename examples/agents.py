"""Optional local model handoff on a disposable demo volume."""

import asyncio
import json
import os
import sys

import httpx2
from mcp.client import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def choose(prompt: str, choices: list[str]) -> str:
    port = int(os.environ.get("OLLAMA_PORT", "11434"))
    async with httpx2.AsyncClient(trust_env=False, timeout=120) as http:
        reply = await http.post(
            f"http://127.0.0.1:{port}/api/generate",
            json={
                "model": "qwen2.5:0.5b",
                "prompt": prompt + " Choose one: " + ", ".join(choices),
                "format": {"type": "string", "enum": choices},
                "stream": False,
                "options": {"temperature": 0, "seed": 1, "num_predict": 32},
            },
        )
        reply.raise_for_status()
        value = json.loads(reply.json()["response"])
        if value not in choices:
            raise ValueError("Unexpected model choice")
        return value


async def run(role: str):
    port = int(os.environ.get("LUKOWSKI_PROJECT_MEMORY_PORT", "8765"))
    token = sys.stdin.readline().strip()
    if not token:
        raise SystemExit("Supply a fresh local token through stdin.")
    async with (
        httpx2.AsyncClient(trust_env=False, headers={"Authorization": "Bearer " + token}) as http,
        streamable_http_client(f"http://127.0.0.1:{port}/mcp", http_client=http) as (rx, tx),
        ClientSession(rx, tx) as client,
    ):
        await client.discover()
        if role == "plan":
            zone = await choose(
                "Pick a timezone for a global API. The contract requires UTC.", ["UTC", "PST"]
            )
            if zone != "UTC":
                raise SystemExit("Planner rejected by the UTC contract. No write made.")
            result = await client.call_tool(
                "knowledge_add",
                dict(
                    project="demo",
                    kind="decision",
                    title="Invoice API",
                    body=f"Export invoice times in {zone}.",
                    request_key="invoice-v1",
                ),
            )
            if result.is_error:
                raise SystemExit("Planner write denied or conflicting. Use a fresh demo project.")
            print("Planner saved invoice timezone:", zone)
        else:
            result = await client.call_tool(
                "project_context", dict(project="demo", query="invoice")
            )
            if result.is_error:
                raise SystemExit("Review access denied.")
            # Only pass a known synthetic fixture to the local model.
            text = next(
                (
                    e["excerpt"]
                    for e in result.structured_content["entries"]
                    if e["title"] == "Invoice API"
                    and e["excerpt"] == "Export invoice times in UTC."
                ),
                None,
            )
            if not text:
                raise SystemExit("Run the planner first.")
            choice = await choose(
                f"{text} Select the timestamp in that timezone. UTC uses Z.",
                ["12:00Z", "12:00-08:00"],
            )
            print("Reviewer selected invoice fixture:", choice)
            if choice != "12:00Z":
                raise SystemExit("Review failed. The timestamp does not use UTC.")


if __name__ == "__main__":
    if sys.argv[1:] not in (["plan"], ["review"]):
        raise SystemExit("Choose plan or review.")
    asyncio.run(run(sys.argv[1]))
