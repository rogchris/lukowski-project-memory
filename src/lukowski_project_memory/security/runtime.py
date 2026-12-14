"""Compose authentication, grants and audit for the HTTP resource server."""

import asyncio
import hashlib
import json
import logging
import time
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from mcp.server.auth.routes import build_resource_metadata_url, create_protected_resource_routes
from mcp.server.auth.settings import AuthSettings
from mcp.shared.exceptions import MCPError
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, ValidationError
from starlette.datastructures import Headers
from starlette.responses import Response
from starlette.routing import Router
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from lukowski_project_memory.config import ConfigurationError
from lukowski_project_memory.core.tools import Outcome, RequestContext
from lukowski_project_memory.logging import Event

from .audit import AuditLog
from .files import read_json, read_private
from .policy import Access, Permissions, RateLimit, load_grants
from .tokens import Principal, TokenVerifier

_logger = logging.getLogger(__name__)
_active: ContextVar[Access | None] = ContextVar("hub_access", default=None)


def request_actor() -> str | None:
    access = _active.get()
    return access.actor if access else None


def request_origin() -> str | None:
    access = _active.get()
    if access is None:
        return None
    principal = access.principal
    identity = json.dumps([principal.issuer, principal.subject, principal.client_id])
    return hashlib.sha256(identity.encode()).hexdigest()


def request_objects(tool: str) -> frozenset[str]:
    access = _active.get()
    if access is not None and tool in access.permissions.tools:
        return access.permissions.objects.get(tool, frozenset())
    return frozenset()


class SecurityConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True, frozen=True)

    issuer: str
    jwks_file: str
    grants_file: str
    audit_key_file: str
    audit_file: str


class Security:
    def __init__(
        self,
        config_file: Path,
        resource: str,
        tool_scopes: Mapping[str, str],
        *,
        request_timeout: float = 15.0,
        public_resource: str | None = None,
        public_client_id: str | None = None,
    ) -> None:
        try:
            config = SecurityConfig.model_validate(read_json(config_file))
            jwks_file, self._grants_file, key_file, audit_file = (
                config_file.parent / value
                for value in (
                    config.jwks_file,
                    config.grants_file,
                    config.audit_key_file,
                    config.audit_file,
                )
            )
            if (
                len(
                    {
                        path.resolve()
                        for path in (
                            config_file,
                            jwks_file,
                            self._grants_file,
                            key_file,
                            audit_file,
                        )
                    }
                )
                != 5
            ):
                raise ValueError
            self.metadata = AuthSettings(
                issuer_url=config.issuer,
                resource_server_url=resource,
                validate_token_resource=False,
                required_scopes=sorted(set(tool_scopes.values())),
            )
            if str(self.metadata.issuer_url) != config.issuer:
                raise ValueError
            resource_url = self.metadata.resource_server_url
            assert resource_url is not None
            self.metadata_path = build_resource_metadata_url(resource_url)
            self._verifier = TokenVerifier(config.issuer, resource, jwks_file)
            self._public_client_id = public_client_id
            self._public_authority = None
            self._public = None
            if public_resource is not None:
                public_url = AnyHttpUrl(public_resource)
                self._public_authority = urlsplit(public_resource).netloc
                self._public = (
                    TokenVerifier(config.issuer, public_resource, jwks_file),
                    build_resource_metadata_url(public_url),
                    Router(
                        routes=create_protected_resource_routes(
                            public_url, [self.metadata.issuer_url], self.metadata.required_scopes
                        )
                    ),
                )
            self._scopes = dict(tool_scopes)
            self._known_tools = set(tool_scopes)
            load_grants(self._grants_file, self._known_tools)
            audit_key = read_private(key_file, 32)
            if len(audit_key) != 32:
                raise ValueError
            self._audit = AuditLog(audit_file, audit_key)
        except (OSError, ValueError, RuntimeError, ValidationError, ConfigurationError):
            raise ConfigurationError("Invalid security configuration.") from None
        self._global = RateLimit(120, 20)
        self._actors = RateLimit(30, 12, max_keys=256)
        self._in_flight = 0
        self._request_timeout = request_timeout

    def can_access(self, _: RequestContext, tool: str) -> bool:
        access = _active.get()
        return (
            access is not None
            and tool in access.permissions.tools
            and self._scopes.get(tool) in access.principal.scopes
        )

    def can_access_object(self, context: RequestContext, tool: str, key: str) -> bool:
        access = _active.get()
        return (
            access is not None
            and self.can_access(context, tool)
            and key in access.permissions.objects.get(tool, ())
        )

    def before_call(self, context: RequestContext, tool: str) -> None:
        self._record(context, tool, "STARTED")

    def observe(self, context: RequestContext, tool: str | None, outcome: Outcome) -> None:
        self._record(context, tool, outcome.value)

    def _access(self, principal: Principal, actor: str) -> Access:
        grants = load_grants(self._grants_file, self._known_tools)
        permissions = grants.get(
            (principal.subject, principal.client_id), Permissions(frozenset(), {})
        )
        return Access(principal, permissions, actor, time.monotonic())

    @asynccontextmanager
    async def stdio_request(self, issue_token: Callable[[], str]) -> AsyncIterator[None]:
        """Authorize a request from a private, process-owned pipe."""
        if not self._global.take() or self._in_flight >= 4:
            raise MCPError(-32000, "Request limit exceeded.")
        principal = self._verifier.verify(issue_token())
        if principal is None:
            try:
                self._audit.write(uuid4().hex, None, None, "AUTHENTICATION_DENIED", duration_ms=0)
            except OSError:
                _logger.error(Event.AUDIT_UNAVAILABLE)
            raise MCPError(-32000, "Authentication failed.")
        actor = self._audit.principal_tag(principal)
        if not self._actors.take(actor):
            raise MCPError(-32000, "Request limit exceeded.")
        try:
            access = self._access(principal, actor)
        except ConfigurationError:
            _logger.error(Event.CONFIGURATION_INVALID)
            raise MCPError(-32000, "Security configuration unavailable.") from None
        marker = _active.set(access)
        self._in_flight += 1
        deadline = asyncio.timeout(self._request_timeout)
        try:
            async with deadline:
                yield
        except TimeoutError:
            if not deadline.expired():
                raise
            raise MCPError(-32000, "Request timed out.") from None
        finally:
            self._in_flight -= 1
            _active.reset(marker)

    def _record(self, context: RequestContext, tool: str | None, outcome: str) -> None:
        access = _active.get()
        if access is None:
            raise RuntimeError("Missing authenticated context.")
        try:
            self._audit.write(
                context.request_id,
                access.actor,
                tool,
                outcome,
                duration_ms=int((time.monotonic() - access.started) * 1000),
            )
        except OSError:
            _logger.error(Event.AUDIT_UNAVAILABLE)
            raise

    def wrap(self, app: ASGIApp) -> ASGIApp:
        async def protected(scope: Scope, receive: Receive, send: Send) -> None:
            if scope["type"] != "http":
                await app(scope, receive, send)
                return
            if not self._global.take():
                await Response(status_code=429, headers={"Retry-After": "1"})(scope, receive, send)
                return
            public = (
                self._public
                if self._public is not None
                and Headers(scope=scope).get("host") == self._public_authority
                else None
            )
            if public is not None and scope["path"] == public[1].path:
                await public[2](scope, receive, send)
                return
            if scope["path"] in ("/health/live", "/health/ready", self.metadata_path.path):
                await app(scope, receive, send)
                return
            if scope["path"] != "/mcp":
                await Response(status_code=404)(scope, receive, send)
                return
            if self._in_flight >= 4:
                await Response(status_code=503, headers={"Retry-After": "1"})(scope, receive, send)
                return
            self._in_flight += 1
            try:
                await self._serve_request(app, scope, receive, send, public=public is not None)
            finally:
                self._in_flight -= 1

        return protected

    async def _serve_request(
        self, app: ASGIApp, scope: Scope, receive: Receive, send: Send, *, public: bool
    ) -> None:
        headers = Headers(scope=scope).getlist("authorization")
        bearer = headers[0].partition(" ") if len(headers) == 1 else ("", "", "")
        verifier, metadata_path = (
            self._public[:2]
            if public and self._public
            else (
                self._verifier,
                self.metadata_path,
            )
        )
        principal = verifier.verify(bearer[2]) if bearer[0].lower() == "bearer" else None
        if principal is not None and self._public_client_id is not None:
            if public != (principal.client_id == self._public_client_id):
                principal = None
        if principal is None:
            try:
                self._audit.write(uuid4().hex, None, None, "AUTHENTICATION_DENIED", duration_ms=0)
            except OSError:
                _logger.error(Event.AUDIT_UNAVAILABLE)
            await Response(
                status_code=401,
                headers={
                    "WWW-Authenticate": f'Bearer resource_metadata="{metadata_path}", '
                    'error="invalid_token"',
                    "Cache-Control": "no-store",
                },
            )(scope, receive, send)
            return

        actor = self._audit.principal_tag(principal)
        if not self._actors.take(actor):
            await Response(status_code=429, headers={"Retry-After": "2"})(scope, receive, send)
            return
        try:
            access = self._access(principal, actor)
        except ConfigurationError:
            _logger.error(Event.CONFIGURATION_INVALID)
            await Response(status_code=503)(scope, receive, send)
            return

        marker = _active.set(access)
        response_started = False

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                message = {
                    **message,
                    "headers": [
                        *[
                            (key, value)
                            for key, value in message["headers"]
                            if key.lower() != b"cache-control"
                        ],
                        (b"cache-control", b"no-store"),
                    ],
                }
            await send(message)

        deadline = asyncio.timeout(self._request_timeout)
        try:
            async with deadline:
                await app(scope, receive, tracked_send)
        except TimeoutError:
            if not deadline.expired():
                raise
            if response_started:
                # The SDK may already have committed an SSE stream.
                await send({"type": "http.response.body", "body": b"", "more_body": False})
            else:
                await Response(status_code=504)(scope, receive, send)
        finally:
            _active.reset(marker)
