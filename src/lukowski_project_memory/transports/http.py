"""Loopback-only HTTP serving with SDK-provided Streamable HTTP."""

from collections.abc import Iterable, Mapping
from pathlib import Path
from urllib.parse import urlsplit

from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send
from uvicorn import Config, Server

from lukowski_project_memory.config import ConfigurationError, Settings
from lukowski_project_memory.core.modules import Core, Module
from lukowski_project_memory.security.runtime import Security

from .mcp import make_server


def _authority(settings: Settings) -> str:
    if settings.http_host not in {"127.0.0.1", "::1"}:
        raise ConfigurationError("HTTP requires a numeric loopback address.")
    address = "[::1]" if settings.http_host == "::1" else settings.http_host
    return f"{address}:{settings.http_port}"


def _transport_app(core: Core, settings: Settings, security: Security | None = None) -> ASGIApp:
    loopback_authority = _authority(settings)
    origin = (
        settings.resource_url.removesuffix("/mcp")
        if settings.resource_url
        else (f"http://{loopback_authority}")
    )
    authority = urlsplit(origin).netloc
    origins = {authority: origin}
    if settings.public_resource_url:
        origins[urlsplit(settings.public_resource_url).netloc] = (
            settings.public_resource_url.removesuffix("/mcp")
        )

    async def live(_: Request) -> JSONResponse:
        return JSONResponse({"status": "live"})

    async def ready(_: Request) -> JSONResponse:
        if core.ready:
            return JSONResponse({"status": "ready"})
        return JSONResponse({"status": "unavailable"}, status_code=503)

    app = make_server(core).streamable_http_app(
        # The SDK can watch disconnects in this mode. Modern short calls still return JSON.
        json_response=False,
        stateless_http=True,
        max_request_body_size=64 * 1024,
        host=settings.http_host,
        transport_security=TransportSecuritySettings(
            allowed_hosts=list(origins),
            allowed_origins=list(origins.values()),
        ),
        auth=security.metadata if security else None,
        custom_starlette_routes=[
            Route("/health/live", live),
            Route("/health/ready", ready),
        ],
    )

    endpoint = security.wrap(app) if security else app

    async def guarded(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = Request(scope).headers
            hosts = headers.getlist("host")
            if len(hosts) != 1 or hosts[0] not in origins:
                await Response(status_code=421)(scope, receive, send)
                return
            if headers.getlist("origin") not in ([], [origins[hosts[0]]]):
                await Response(status_code=403)(scope, receive, send)
                return
        await endpoint(scope, receive, send)

    return guarded


def make_http_app(
    modules: Iterable[Module], settings: Settings, tool_scopes: Mapping[str, str]
) -> ASGIApp:
    authority = _authority(settings)
    if settings.security_file is None:
        raise ConfigurationError("HTTP requires a private security configuration.")
    resource = settings.resource_url or f"http://{authority}/mcp"
    security = Security(
        Path(settings.security_file),
        resource,
        tool_scopes,
        public_resource=settings.public_resource_url,
        public_client_id=settings.public_client_id,
    )
    core = Core(
        modules,
        settings.enabled_modules,
        can_access=security.can_access,
        before_call=security.before_call,
        can_access_object=security.can_access_object,
        on_outcome=security.observe,
    )
    return _transport_app(core, settings, security)


async def serve_http(
    modules: Iterable[Module], settings: Settings, tool_scopes: Mapping[str, str]
) -> None:
    app = make_http_app(modules, settings, tool_scopes)
    server = Server(
        Config(
            app,
            host=settings.http_host,
            port=settings.http_port,
            uds=settings.http_socket,
            workers=1,
            lifespan="on",
            proxy_headers=False,
            log_config=None,
            access_log=False,
            ws="none",
            timeout_graceful_shutdown=15,
        )
    )
    await server.serve()
    if not server.started:
        raise RuntimeError("HTTP transport failed to start.")
