"""Map core declarations and outcomes to official SDK handlers."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

from mcp import types
from mcp.server import Server, ServerRequestContext

from lukowski_project_memory.core.modules import Core
from lukowski_project_memory.core.tools import Outcome, RequestContext, ToolRegistry


def make_server(core: Core, *, instructions: str | None = None) -> Server[ToolRegistry]:
    @asynccontextmanager
    async def lifespan(_: Server[ToolRegistry]) -> AsyncIterator[ToolRegistry]:
        async with core.lifespan() as registry:
            yield registry

    async def list_tools(
        ctx: ServerRequestContext[ToolRegistry, object],
        params: types.PaginatedRequestParams | None,
    ) -> types.ListToolsResult:
        context = RequestContext.create(ctx.protocol_version)
        entries = ctx.lifespan_context.list_tools(context)
        return types.ListToolsResult(
            tools=[
                types.Tool(
                    name=entry.tool.name,
                    description=entry.tool.description,
                    inputSchema=entry.input_schema,
                    outputSchema=entry.output_schema,
                    annotations=types.ToolAnnotations(
                        readOnlyHint=entry.tool.read_only,
                        destructiveHint=False if not entry.tool.read_only else None,
                        idempotentHint=entry.tool.idempotent if not entry.tool.read_only else None,
                        openWorldHint=False if not entry.tool.read_only else None,
                    ),
                )
                for entry in entries
            ]
        )

    async def call_tool(
        ctx: ServerRequestContext[ToolRegistry, object], params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        context = RequestContext.create(ctx.protocol_version)
        result = await ctx.lifespan_context.call(context, params.name, params.arguments or {})
        if result.code is not Outcome.OK:
            return types.CallToolResult(
                content=[types.TextContent(type="text", text=result.code.value)], isError=True
            )
        return types.CallToolResult(
            content=[
                types.TextContent(type="text", text=json.dumps(result.data, separators=(",", ":")))
            ],
            structuredContent=result.data,
            isError=False,
        )

    server = Server(
        "lukowski-project-memory",
        version=version("lukowski-project-memory"),
        instructions=instructions,
        lifespan=lifespan,
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )
    server.middleware.clear()
    return server
