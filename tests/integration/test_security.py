"""Verify the deployed HTTP composition with an ephemeral synthetic issuer."""

import asyncio
import hashlib
import json
import time
from base64 import urlsafe_b64encode
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from mcp.client import ClientSession
from mcp.client.auth.oauth2 import OAuthClientProvider
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.auth import (
    AuthorizationCodeResult,
    OAuthClientInformationFull,
    OAuthClientMetadata,
    OAuthToken,
)
from test_streamable_http import lifespan

from lukowski_project_memory.config import ConfigurationError, Settings
from lukowski_project_memory.core.modules import Module
from lukowski_project_memory.core.tools import Tool
from lukowski_project_memory.modules.synthetic import SYNTHETIC_MODULE, AddInput, AddOutput, add
from lukowski_project_memory.security.runtime import Security
from lukowski_project_memory.transports.http import make_http_app

ORIGIN = "http://127.0.0.1:8765"
RESOURCE = f"{ORIGIN}/mcp"
ISSUER = "https://issuer.synthetic.invalid"
SCOPES = {"synthetic_add": "synthetic.add.read"}


class SyntheticIssuer:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.chmod(0o700)
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public = json.loads(RSAAlgorithm.to_jwk(self.key.public_key()))
        self.write("jwks.json", {"keys": [{**public, "kid": "synthetic-key"}]})
        self.write_grants()
        self.write(
            "security.json",
            {
                "issuer": ISSUER,
                "jwks_file": "jwks.json",
                "grants_file": "grants.json",
                "audit_key_file": "audit-key",
                "audit_file": "audit.jsonl",
            },
        )
        self.file("audit-key").write_bytes(b"synthetic-test-audit-seed-only!!")
        self.file("audit-key").chmod(0o600)

    def file(self, name: str) -> Path:
        return self.path / name

    def write(self, name: str, data: Any) -> None:
        target = self.file(name)
        target.write_text(json.dumps(data), encoding="utf-8")
        target.chmod(0o600)

    def write_grants(self) -> None:
        self.write(
            "grants.json",
            [
                {
                    "subject": "synthetic-subject",
                    "client_id": "synthetic-client",
                    "tools": ["synthetic_add"],
                }
            ],
        )

    def token(self, *, typ: str = "at+jwt", kid: str = "synthetic-key", **changes: Any) -> str:
        now = int(time.time())
        claims = {
            "iss": ISSUER,
            "aud": RESOURCE,
            "sub": "synthetic-subject",
            "client_id": "synthetic-client",
            "scope": "synthetic.add.read",
            "jti": "synthetic-token-id",
            "iat": now,
            "exp": now + 90,
            **changes,
        }
        return jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": kid, "typ": typ})

    def app(self, *, enabled: bool = True):
        settings = Settings(
            security_file=str(self.file("security.json")),
            enabled_modules=("synthetic",) if enabled else (),
        )
        return make_http_app([SYNTHETIC_MODULE], settings, SCOPES)


@pytest.fixture
def issuer(tmp_path: Path) -> SyntheticIssuer:
    return SyntheticIssuer(tmp_path)


def test_oauth_discovery_and_unauthenticated_denial(issuer: SyntheticIssuer) -> None:
    async def run() -> None:
        app = issuer.app()
        async with (
            lifespan(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url=ORIGIN) as http,
        ):
            denied = await http.post("/mcp")
            assert denied.status_code == 401
            metadata = f"{ORIGIN}/.well-known/oauth-protected-resource/mcp"
            assert f'resource_metadata="{metadata}"' in denied.headers["www-authenticate"]
            discovered = (await http.get(metadata)).json()
            assert discovered["resource"] == RESOURCE
            assert discovered["authorization_servers"] == [ISSUER]
            assert discovered["scopes_supported"] == ["synthetic.add.read"]
            assert (await http.get("/health/ready")).json() == {"status": "ready"}
            assert (await http.post("/register")).status_code == 404

    asyncio.run(asyncio.wait_for(run(), 5))


@pytest.mark.parametrize(
    "failure",
    [
        "signature",
        "expired",
        "future",
        "audience",
        "issuer",
        "key",
        "type",
        "long",
        "aud-list",
        "client-type",
        "duplicate-credentials",
        "missing-scope",
        "invalid-scope",
    ],
)
def test_invalid_tokens_are_rejected(issuer: SyntheticIssuer, failure: str) -> None:
    now = int(time.time())
    overrides = {
        "expired": {"exp": now - 1, "iat": now - 120},
        "future": {"nbf": now + 60},
        "audience": {"aud": "https://other.synthetic.invalid/mcp"},
        "issuer": {"iss": "https://other.synthetic.invalid"},
        "key": {"kid": "wrong-key"},
        "type": {"typ": "JWT"},
        "long": {"exp": now + 601},
        "aud-list": {"aud": [RESOURCE]},
        "client-type": {"client_id": True},
        "missing-scope": {"scope": None},
        "invalid-scope": {"scope": "synthetic.add.read\n"},
    }
    token = issuer.token(**overrides.get(failure, {}))
    if failure == "signature":
        prefix, signature = token.rsplit(".", 1)
        token = prefix + "." + ("A" if signature[0] != "A" else "B") + signature[1:]
    authorization = [("authorization", f"Bearer {token}")]
    if failure == "duplicate-credentials":
        authorization *= 2

    async def run() -> None:
        app = issuer.app()
        async with (
            lifespan(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app)) as http,
        ):
            response = await http.post(RESOURCE, headers=authorization)
            assert response.status_code == 401
            assert token not in response.text

    asyncio.run(asyncio.wait_for(run(), 5))


@pytest.mark.parametrize("reason", ["scope", "subject", "client", "disabled", "revoked"])
def test_listing_and_direct_calls_enforce_current_grants(
    issuer: SyntheticIssuer, reason: str
) -> None:
    overrides = {
        "scope": {"scope": "synthetic.unrelated.read"},
        "subject": {"sub": "unassigned"},
        "client": {"client_id": "unassigned"},
    }

    async def run() -> None:
        app = issuer.app(enabled=reason != "disabled")
        async with (
            lifespan(app),
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                headers={"Authorization": f"Bearer {issuer.token(**overrides.get(reason, {}))}"},
            ) as http,
            streamable_http_client(RESOURCE, http_client=http) as (reader, writer),
            ClientSession(reader, writer, read_timeout_seconds=2) as client,
        ):
            await client.discover()
            if reason == "revoked":
                available = (await client.list_tools()).tools
                assert [tool.name for tool in available] == ["synthetic_add"]
                issuer.write("grants.json", [])
            assert (await client.list_tools()).tools == []
            result = await client.call_tool("synthetic_add", {"left": 2, "right": 3})
            assert result.is_error and result.content[0].text == "UNKNOWN_TOOL"

    asyncio.run(asyncio.wait_for(run(), 5))


def test_audit_has_no_raw_identity_and_failure_withholds_results(issuer: SyntheticIssuer) -> None:
    async def run() -> None:
        app = issuer.app()
        token = issuer.token()
        async with (
            lifespan(app),
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                headers={"Authorization": f"Bearer {token}"},
            ) as http,
            streamable_http_client(RESOURCE, http_client=http) as (reader, writer),
            ClientSession(reader, writer, read_timeout_seconds=2) as client,
        ):
            await client.discover()
            outcome = await client.call_tool("synthetic_add", {"left": 2, "right": 7})
            assert outcome.structured_content == {"total": 9}
            audit = issuer.file("audit.jsonl")
            raw = audit.read_text()
            events = [json.loads(line) for line in raw.splitlines()]
            assert [event["outcome"] for event in events] == ["STARTED", "OK"]
            assert events[0]["request_id"] == events[1]["request_id"]
            assert events[0]["actor"] == events[1]["actor"]
            assert token not in raw and "synthetic-subject" not in raw
            assert "synthetic-client" not in raw and "left" not in raw and "total" not in raw
            audit.chmod(0o644)
            blocked = await client.call_tool("synthetic_add", {"left": 8, "right": 4})
            assert blocked.is_error and blocked.content[0].text == "TOOL_FAILED"
            assert blocked.structured_content is None and audit.read_text() == raw

    asyncio.run(asyncio.wait_for(run(), 5))


@pytest.mark.parametrize("invalid", ["file-mode", "symlink", "missing", "insecure-issuer"])
def test_unsafe_security_config_prevents_start(issuer: SyntheticIssuer, invalid: str) -> None:
    path = issuer.file("security.json")
    if invalid == "file-mode":
        issuer.file("audit-key").chmod(0o644)
    elif invalid == "symlink":
        path.rename(issuer.file("redirected.json"))
        path.symlink_to(issuer.file("redirected.json"))
    elif invalid == "missing":
        path.unlink()
    else:
        data = json.loads(path.read_text())
        data["issuer"] = "http://issuer.synthetic.invalid"
        issuer.write("security.json", data)
    with pytest.raises(ConfigurationError, match="Invalid security configuration"):
        issuer.app()


def test_http_requires_security_config() -> None:
    with pytest.raises(ConfigurationError, match="HTTP requires"):
        make_http_app([], Settings(), {})


def test_rate_limit_is_per_verified_principal(issuer: SyntheticIssuer) -> None:
    async def run() -> None:
        app = issuer.app()
        async with (
            lifespan(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app)) as http,
        ):

            async def post(token: str) -> int:
                response = await http.post(RESOURCE, headers={"Authorization": f"Bearer {token}"})
                return response.status_code

            first = issuer.token()
            results = [await post(first) for _ in range(13)]
            assert results.count(429) == 1
            assert await post(issuer.token(sub="second-subject")) != 429

    asyncio.run(asyncio.wait_for(run(), 5))


def test_sdk_oauth_with_preregistered_client_and_pkce(issuer: SyntheticIssuer) -> None:
    redirect_uri = "http://127.0.0.1:9876/callback"
    registered = OAuthClientInformationFull(
        client_id="synthetic-client",
        redirect_uris=[redirect_uri],
        token_endpoint_auth_method="none",
    )

    class Storage:
        tokens: OAuthToken | None = None

        async def get_tokens(self) -> OAuthToken | None:
            return self.tokens

        async def set_tokens(self, tokens: OAuthToken) -> None:
            self.tokens = tokens

        async def get_client_info(self) -> OAuthClientInformationFull:
            return registered

        async def set_client_info(self, _: OAuthClientInformationFull) -> None:
            pytest.fail("The SDK attempted to register a client")

    async def run() -> None:
        app = issuer.app()
        hub = httpx2.ASGITransport(app=app)
        authorization: dict[str, list[str]] = {}
        exchanges = 0

        async def authorize(url: str) -> None:
            assert urlsplit(url)._replace(query="").geturl() == f"{ISSUER}/authorize"
            authorization.update(parse_qs(urlsplit(url).query))
            assert authorization["redirect_uri"] == [redirect_uri]
            assert authorization["resource"] == [RESOURCE]
            assert authorization["client_id"] == ["synthetic-client"]
            assert authorization["code_challenge_method"] == ["S256"]

        async def callback() -> AuthorizationCodeResult:
            return AuthorizationCodeResult(
                code="synthetic-code", state=authorization["state"][0], iss=ISSUER
            )

        async def dispatch(request: httpx2.Request) -> httpx2.Response:
            nonlocal exchanges
            if str(request.url).startswith(f"{ORIGIN}/"):
                return await hub.handle_async_request(request)
            if str(request.url) == f"{ISSUER}/.well-known/oauth-authorization-server":
                return httpx2.Response(
                    200,
                    json={
                        "issuer": ISSUER,
                        "authorization_endpoint": f"{ISSUER}/authorize",
                        "token_endpoint": f"{ISSUER}/token",
                        "response_types_supported": ["code"],
                        "grant_types_supported": ["authorization_code"],
                        "token_endpoint_auth_methods_supported": ["none"],
                        "code_challenge_methods_supported": ["S256"],
                        "authorization_response_iss_parameter_supported": True,
                    },
                )
            assert str(request.url) == f"{ISSUER}/token"
            exchanges += 1
            form = parse_qs((await request.aread()).decode())
            assert form["resource"] == [RESOURCE]
            assert form["code"] == ["synthetic-code"]
            assert form["client_id"] == ["synthetic-client"]
            digest = hashlib.sha256(form["code_verifier"][0].encode()).digest()
            assert [urlsafe_b64encode(digest).decode().rstrip("=")] == authorization[
                "code_challenge"
            ]
            return httpx2.Response(
                200, json={"access_token": issuer.token(), "token_type": "Bearer", "expires_in": 90}
            )

        auth = OAuthClientProvider(
            RESOURCE,
            OAuthClientMetadata(
                redirect_uris=[redirect_uri],
                token_endpoint_auth_method="none",
                scope="synthetic.add.read",
            ),
            Storage(),
            authorize,
            callback,
        )
        async with (
            lifespan(app),
            httpx2.AsyncClient(transport=httpx2.MockTransport(dispatch), auth=auth) as http,
            streamable_http_client(RESOURCE, http_client=http) as (reader, writer),
            ClientSession(reader, writer, read_timeout_seconds=3) as client,
        ):
            await client.discover()
            result = await client.call_tool("synthetic_add", {"left": 2, "right": 7})
            assert result.structured_content == {"total": 9}
            assert exchanges == 1

    asyncio.run(asyncio.wait_for(run(), 6))


def test_object_grant_is_checked_before_dispatch(issuer: SyntheticIssuer) -> None:
    @asynccontextmanager
    async def open_module() -> AsyncIterator[list[Tool[AddInput, AddOutput]]]:
        yield [
            Tool(
                "synthetic_add",
                "Bounded synthetic test.",
                AddInput,
                AddOutput,
                add,
                object_key=lambda item: f"number:{item.left}",
            )
        ]

    issuer.write(
        "grants.json",
        [
            {
                "subject": "synthetic-subject",
                "client_id": "synthetic-client",
                "tools": ["synthetic_add"],
                "objects": {"synthetic_add": ["number:2"]},
            }
        ],
    )

    async def run() -> None:
        settings = Settings(
            security_file=str(issuer.file("security.json")), enabled_modules=("synthetic",)
        )
        app = make_http_app([Module("synthetic", open_module)], settings, SCOPES)
        async with (
            lifespan(app),
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                headers={"Authorization": f"Bearer {issuer.token()}"},
            ) as http,
            streamable_http_client(RESOURCE, http_client=http) as (reader, writer),
            ClientSession(reader, writer, read_timeout_seconds=2) as client,
        ):
            await client.discover()
            forbidden = await client.call_tool("synthetic_add", {"left": 3, "right": 7})
            assert forbidden.is_error and forbidden.content[0].text == "UNKNOWN_TOOL"
            allowed = await client.call_tool("synthetic_add", {"left": 2, "right": 7})
            assert allowed.structured_content == {"total": 9}
            assert "number:" not in issuer.file("audit.jsonl").read_text()

    asyncio.run(asyncio.wait_for(run(), 5))


def test_request_deadline_and_concurrency_release_slots(issuer: SyntheticIssuer) -> None:
    async def run() -> None:
        full = asyncio.Event()
        entries = 0

        async def stalled(*_) -> None:
            nonlocal entries
            entries += 1
            if entries == 4:
                full.set()
            await asyncio.Future()

        app = Security(issuer.file("security.json"), RESOURCE, SCOPES, request_timeout=0.1).wrap(
            stalled
        )
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app)) as http:

            async def post() -> int:
                response = await http.post(
                    RESOURCE, headers={"Authorization": f"Bearer {issuer.token()}"}
                )
                return response.status_code

            requests = asyncio.gather(*(post() for _ in range(4)))
            await asyncio.wait_for(full.wait(), 1)
            assert await post() == 503
            assert await requests == [504] * 4
            assert await post() == 504

    asyncio.run(asyncio.wait_for(run(), 5))


def test_invalid_grant_reload_fails_closed(issuer: SyntheticIssuer) -> None:
    async def run() -> None:
        app = issuer.app()
        async with (
            lifespan(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app)) as http,
        ):
            issuer.write("grants.json", [{"subject": "synthetic-private-grant"}])
            response = await http.post(
                RESOURCE, headers={"Authorization": f"Bearer {issuer.token()}"}
            )
            assert response.status_code == 503
            assert "synthetic-private-grant" not in response.text

    asyncio.run(asyncio.wait_for(run(), 5))


def test_restarted_hub_loads_rotated_keys(issuer: SyntheticIssuer) -> None:
    old_token = issuer.token()
    issuer.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = json.loads(RSAAlgorithm.to_jwk(issuer.key.public_key()))
    issuer.write("jwks.json", {"keys": [{**public, "kid": "next-key"}]})

    async def run() -> None:
        app = issuer.app()
        async with (
            lifespan(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app)) as http,
        ):
            old = await http.post(RESOURCE, headers={"Authorization": f"Bearer {old_token}"})
            assert old.status_code == 401
            rotated = await http.post(
                RESOURCE, headers={"Authorization": f"Bearer {issuer.token(kid='next-key')}"}
            )
            assert rotated.status_code == 400  # Authentication succeeded; the MCP body is absent.

    asyncio.run(asyncio.wait_for(run(), 5))
