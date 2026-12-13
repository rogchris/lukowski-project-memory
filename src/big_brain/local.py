"""Single-user Compose launcher. Signing material lives only in tmpfs."""

import json
import os
import secrets
import sys
import time
from pathlib import Path
from urllib.request import urlopen

import jwt
import uvicorn
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from big_brain.config import Settings
from big_brain.modules.knowledge.module import KNOWLEDGE_SCOPES, make_knowledge_module
from big_brain.security.runtime import request_origin
from big_brain.transports.http import make_http_app

TEMP = Path("/tmp/brain")
DATA = Path("/data")
ISSUER = "https://local.invalid"


def main() -> None:
    port = int(os.environ.get("BRAIN_PORT", "8765"))
    origin = f"http://127.0.0.1:{port}"
    if sys.argv[1:] == ["check"]:
        with urlopen(origin + "/health/ready", timeout=3) as response:
            assert response.status == 200
        return
    if sys.argv[1:] == ["token"]:
        now = int(time.time())
        claims = dict(
            iss=ISSUER,
            aud=origin + "/mcp",
            sub="local",
            client_id="local",
            scope="knowledge.read knowledge.write",
            jti=secrets.token_hex(16),
            iat=now,
            exp=now + 600,
        )
        print(
            jwt.encode(
                claims,
                (TEMP / "sign").read_bytes(),
                algorithm="RS256",
                headers={"kid": "local", "typ": "at+jwt"},
            )
        )
        return
    if sys.argv[1:]:
        raise SystemExit("Expected check, token or no arguments")
    os.umask(0o077)
    TEMP.mkdir(mode=0o700, exist_ok=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    (TEMP / "sign").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    public = json.loads(RSAAlgorithm.to_jwk(key.public_key()))
    (TEMP / "jwks").write_text(json.dumps({"keys": [{**public, "kid": "local"}]}))
    (TEMP / "grants").write_text(
        json.dumps(
            [
                dict(
                    subject="local",
                    client_id="local",
                    tools=list(KNOWLEDGE_SCOPES),
                    objects={name: ["demo"] for name in KNOWLEDGE_SCOPES},
                )
            ]
        )
    )
    audit_key = DATA / "audit-key"
    if not audit_key.exists():
        with audit_key.open("xb") as file:
            file.write(secrets.token_bytes(32))
    config = TEMP / "security.json"
    config.write_text(
        json.dumps(
            dict(
                issuer=ISSUER,
                jwks_file="jwks",
                grants_file="grants",
                audit_key_file=str(audit_key),
                audit_file=str(DATA / "audit.jsonl"),
            )
        )
    )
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


if __name__ == "__main__":
    main()
