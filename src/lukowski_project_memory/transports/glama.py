"""Serve a private Glama stdio process with isolated demo knowledge."""

import asyncio
import io
import logging
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import anyio
from mcp.server import ServerRequestContext
from mcp.server.context import CallNext, HandlerResult
from mcp.server.stdio import stdio_server

from lukowski_project_memory.config import ConfigurationError
from lukowski_project_memory.core.modules import Core
from lukowski_project_memory.core.tools import ToolRegistry
from lukowski_project_memory.local import issue_token, prepare_local_security
from lukowski_project_memory.logging import Event, configure_logging
from lukowski_project_memory.modules.knowledge.module import KNOWLEDGE_SCOPES, make_knowledge_module
from lukowski_project_memory.security.runtime import Security, request_origin
from lukowski_project_memory.transports.mcp import make_server

_AUDIENCE = "http://127.0.0.1:8765"
_FTS_FIX_SOURCE = "c63252be05c68d554991a6c822b67595ea358916c16f2c27d1c611000e56a985"
_MAX_MESSAGE_BYTES = 64 * 1024
_logger = logging.getLogger(__name__)


class _BoundedInput(io.TextIOBase):
    def readline(self, size: int = -1) -> str:
        line = sys.stdin.buffer.readline(_MAX_MESSAGE_BYTES + 1)
        if len(line) > _MAX_MESSAGE_BYTES:
            raise ValueError("Stdio message exceeds the transport limit.")
        return line.decode("utf-8")


def _check_runtime() -> None:
    if os.name != "posix" or sqlite3.sqlite_version_info < (3, 55, 0):
        raise ConfigurationError("Glama requires a supported platform and patched SQLite.")
    try:
        with closing(sqlite3.connect(":memory:")) as db:
            source = db.execute("SELECT sqlite_source_id()").fetchone()[0]
            if sqlite3.sqlite_version_info == (3, 55, 0) and source.split()[-1] != _FTS_FIX_SOURCE:
                raise ConfigurationError("Unverified SQLite 3.55.0 build.")
            db.execute("CREATE VIRTUAL TABLE probe USING fts5(body)")
    except sqlite3.Error:
        raise ConfigurationError("Glama requires FTS5.") from None


async def _serve(directory: Path) -> None:
    data = directory / "data"
    data.mkdir(mode=0o700)
    security_dir = directory / "security"
    config = prepare_local_security(data, security_dir)
    security = Security(config, _AUDIENCE + "/mcp", KNOWLEDGE_SCOPES)
    core = Core(
        [make_knowledge_module(data, origin=request_origin)],
        ("knowledge",),
        can_access=security.can_access,
        before_call=security.before_call,
        can_access_object=security.can_access_object,
        on_outcome=security.observe,
    )
    server = make_server(core)

    async def authorize(
        ctx: ServerRequestContext[ToolRegistry, object], call_next: CallNext
    ) -> HandlerResult:
        async with security.stdio_request(
            lambda: issue_token(_AUDIENCE, reader=False, signing_key=security_dir / "sign")
        ):
            return await call_next(ctx)

    server.middleware.append(authorize)
    async with stdio_server(stdin=anyio.wrap_file(_BoundedInput())) as (receive, send):
        await server.run(receive, send, server.create_initialization_options())


def main() -> int:
    configure_logging()
    try:
        _check_runtime()
    except ConfigurationError:
        _logger.error(Event.GLAMA_RUNTIME_UNSUPPORTED)
        return 2
    try:
        with TemporaryDirectory(prefix="lpm-glama-") as work:
            asyncio.run(_serve(Path(work)))
    except (ConfigurationError, OSError):
        _logger.error(Event.CONFIGURATION_INVALID)
        return 2
    except KeyboardInterrupt:
        return 0
    except (Exception, SystemExit):
        _logger.error(Event.TRANSPORT_FAILED)
        return 1
    return 0
