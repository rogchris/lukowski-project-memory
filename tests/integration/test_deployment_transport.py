"""Exercise the production ingress contract without opening a network socket."""

import asyncio

import httpx2
import pytest
from test_security import SCOPES, SyntheticIssuer
from test_streamable_http import lifespan

from lukowski_project_memory.config import ConfigurationError, Settings, load_settings
from lukowski_project_memory.modules.synthetic import SYNTHETIC_MODULE
from lukowski_project_memory.transports.http import make_http_app

_RESOURCE = "https://hub.example.invalid/mcp"
_SOCKET = "/run/hub-socket/hub.sock"


@pytest.mark.parametrize(
    ("socket", "resource"),
    [
        (None, _RESOURCE),
        (_SOCKET, None),
        ("relative.sock", _RESOURCE),
        ("/run/not-a-socket", _RESOURCE),
        (_SOCKET, "http://hub.example.invalid/mcp"),
        (_SOCKET, "https://user@hub.example.invalid/mcp"),
        (_SOCKET, _RESOURCE + "/"),
        (_SOCKET, _RESOURCE + "?param=1"),
    ],
)
def test_deployment_settings_reject_invalid_resource_pair(socket, resource) -> None:
    env = {
        key: value
        for key, value in {
            "LUKOWSKI_PROJECT_MEMORY_HTTP_SOCKET": socket,
            "LUKOWSKI_PROJECT_MEMORY_RESOURCE_URL": resource,
        }.items()
        if value is not None
    }
    with pytest.raises(ConfigurationError):
        load_settings(env)


def test_ingress_uses_external_audience_and_exact_authority(tmp_path) -> None:
    issuer = SyntheticIssuer(tmp_path)
    settings = Settings(
        security_file=str(issuer.file("security.json")),
        http_socket=_SOCKET,
        resource_url=_RESOURCE,
    )

    async def run() -> None:
        app = make_http_app([SYNTHETIC_MODULE], settings, SCOPES)
        assert settings.http_socket == _SOCKET
        async with (
            lifespan(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app)) as client,
        ):
            forbidden = await client.post(_RESOURCE, headers={"Origin": "https://foreign.invalid"})
            assert forbidden.status_code == 403
            wrong_host = await client.post(_RESOURCE, headers={"Host": "localhost:8765"})
            assert wrong_host.status_code == 421
            denied = await client.post(
                _RESOURCE, headers={"Authorization": f"Bearer {issuer.token()}"}
            )
            assert denied.status_code == 401
            metadata = _RESOURCE.removesuffix("/mcp") + "/.well-known/oauth-protected-resource/mcp"
            assert metadata in denied.headers["www-authenticate"]
            assert (await client.get(metadata)).json()["resource"] == _RESOURCE
            token = issuer.token(aud=_RESOURCE)
            permitted = await client.post(
                _RESOURCE,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Origin": _RESOURCE.removesuffix("/mcp"),
                },
            )
            # The request reaches the SDK, which rejects the deliberately missing body.
            assert permitted.status_code == 400

    asyncio.run(asyncio.wait_for(run(), 5))


def test_public_ingress_binds_host_metadata_audience_and_client(tmp_path) -> None:
    issuer = SyntheticIssuer(tmp_path)
    public = "https://public.example.invalid/mcp"
    public_client = "public-client"
    settings = Settings(
        security_file=str(issuer.file("security.json")),
        http_socket=_SOCKET,
        resource_url=_RESOURCE,
        public_resource_url=public,
        public_client_id=public_client,
    )

    async def run() -> None:
        app = make_http_app([SYNTHETIC_MODULE], settings, SCOPES)
        async with (
            lifespan(app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app)) as client,
        ):
            for resource, client_id in ((_RESOURCE, "synthetic-client"), (public, public_client)):
                origin = resource.removesuffix("/mcp")
                metadata = origin + "/.well-known/oauth-protected-resource/mcp"
                assert (await client.get(metadata)).json()["resource"] == resource
                other = public if resource == _RESOURCE else _RESOURCE
                other_client = public_client if resource == _RESOURCE else "synthetic-client"
                for audience, token_client, status in (
                    (resource, client_id, 200),
                    (other, client_id, 401),
                    (resource, other_client, 401),
                ):
                    token = issuer.token(aud=audience, client_id=token_client)
                    response = await client.post(
                        resource,
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Origin": origin,
                            "Accept": "application/json, text/event-stream",
                        },
                        json={
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": "initialize",
                            "params": {
                                "protocolVersion": "2025-06-18",
                                "capabilities": {},
                                "clientInfo": {"name": "ingress-test", "version": "1"},
                            },
                        },
                    )
                    assert response.status_code == status
                    if status == 401:
                        assert metadata in response.headers["www-authenticate"]
                crossed = await client.post(
                    resource, headers={"Origin": other.removesuffix("/mcp")}
                )
                assert crossed.status_code == 403

    asyncio.run(asyncio.wait_for(run(), 5))
