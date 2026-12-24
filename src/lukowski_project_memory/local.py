"""Single-user Compose launcher. Signing material lives only in tmpfs."""

import json
import os
import secrets
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Literal
from urllib.request import urlopen

import jwt
import uvicorn
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from lukowski_project_memory.config import Settings
from lukowski_project_memory.modules.knowledge.module import (
    KNOWLEDGE_SCOPES,
    PROPOSAL_SCOPES,
    make_knowledge_module,
)
from lukowski_project_memory.security.files import read_private
from lukowski_project_memory.security.runtime import request_origin
from lukowski_project_memory.transports.http import make_http_app

TEMP = Path("/tmp/brain")
DATA = Path("/data")
ISSUER = "https://local.invalid"

type Role = Literal["writer", "reader", "proposer"]
_ROLES: dict[str, tuple[str, str]] = {
    "writer": ("local", "knowledge.read knowledge.write"),
    "reader": ("reader", "knowledge.read"),
    "proposer": ("proposer", "knowledge.read knowledge.propose"),
}


def issue_token(origin: str, role: Role, *, signing_key: Path | None = None) -> str:
    client_id, scope = _ROLES[role]
    now = int(time.time())
    claims = dict(
        iss=ISSUER,
        aud=origin + "/mcp",
        sub="local",
        client_id=client_id,
        scope=scope,
        jti=secrets.token_hex(16),
        iat=now,
        exp=now + 600,
    )
    return jwt.encode(
        claims,
        read_private(signing_key if signing_key is not None else TEMP / "sign", 4096),
        algorithm="RS256",
        headers={"kid": "local", "typ": "at+jwt"},
    )


def main() -> None:
    raw = os.environ.get("LUKOWSKI_PROJECT_MEMORY_PORT", "8765")
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 5 or not 1024 <= int(raw) <= 65535:
        raise SystemExit(
            "Set LUKOWSKI_PROJECT_MEMORY_PORT to a numeric port between 1024 and 65535."
        )
    port = int(raw)
    origin = f"http://127.0.0.1:{port}"
    if sys.argv[1:] == ["check"]:
        with urlopen(origin + "/health/ready", timeout=3) as response:
            assert response.status == 200
        return
    if sys.argv[1:] in (["token"], ["token", "reader"]):
        print(issue_token(origin, "reader" if sys.argv[-1] == "reader" else "writer"))
        return
    if sys.argv[1:]:
        raise SystemExit("Expected check, token or no arguments")
    config = prepare_local_security(DATA, TEMP)
    settings = Settings(
        http_port=port,
        security_file=str(config),
        enabled_modules=("knowledge",),
        knowledge_dir=str(DATA),
    )
    module = make_knowledge_module(DATA, origin=request_origin)
    app = make_http_app([module], settings, KNOWLEDGE_SCOPES)
    # Docker forwards the published loopback port to the container interface.
    uvicorn.run(app, host="0.0.0.0", port=port, proxy_headers=False, access_log=False, ws="none")


def prepare_local_security(
    data: Path,
    security_dir: Path,
    projects: Sequence[str] = ("demo",),
    *,
    proposer: bool = False,
) -> Path:
    os.umask(0o077)
    security_dir.mkdir(mode=0o700, exist_ok=True)
    if (
        security_dir.is_symlink()
        or security_dir.stat().st_uid != os.getuid()
        or security_dir.stat().st_mode & 0o077
    ):
        raise SystemExit("Unsafe token directory. Recreate the container.")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    (security_dir / "sign").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    public = json.loads(RSAAlgorithm.to_jwk(key.public_key()))
    (security_dir / "jwks").write_text(json.dumps({"keys": [{**public, "kid": "local"}]}))
    reads = [name for name, scope in KNOWLEDGE_SCOPES.items() if scope == "knowledge.read"]
    grants = {"local": list(KNOWLEDGE_SCOPES), "reader": reads}
    if proposer:
        grants = {"proposer": [*reads, *PROPOSAL_SCOPES]}
    (security_dir / "grants").write_text(
        json.dumps(
            [
                dict(
                    subject="local",
                    client_id=client_id,
                    tools=tools,
                    objects={name: list(projects) for name in tools},
                )
                for client_id, tools in grants.items()
            ]
        )
    )
    audit_key = data / "audit-key"
    if not audit_key.exists():
        if (data / "knowledge.sqlite3").exists():
            raise SystemExit("Restore the original audit-key before opening existing memory.")
        with audit_key.open("xb") as file:
            file.write(secrets.token_bytes(32))
    config = security_dir / "security.json"
    config.write_text(
        json.dumps(
            dict(
                issuer=ISSUER,
                jwks_file="jwks",
                grants_file="grants",
                audit_key_file=str(audit_key),
                audit_file=str(data / "audit.jsonl"),
            )
        )
    )
    return config


if __name__ == "__main__":
    main()
