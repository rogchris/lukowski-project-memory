"""Validate audience-bound access tokens using locally provisioned JWKS."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlsplit

import jwt
from jwt.algorithms import RSAAlgorithm

from lukowski_project_memory.config import ConfigurationError

from .files import read_json

_TOKEN_ID = re.compile(r"[ -~]{1,200}")
_SCOPE = re.compile(r"[!-!#-\[\]-~]{1,100}")


def valid_identity(value: Any) -> bool:
    return isinstance(value, str) and bool(_TOKEN_ID.fullmatch(value)) and bool(value.strip())


@dataclass(frozen=True)
class Principal:
    issuer: str
    subject: str
    client_id: str
    scopes: frozenset[str]


class TokenVerifier:
    def __init__(self, issuer: str, resource: str, jwks_file: Path) -> None:
        try:
            url = urlsplit(issuer)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username is not None
                or url.password is not None
                or url.query
                or url.fragment
                or any(not 33 <= ord(char) <= 126 for char in issuer)
            ):
                raise ValueError
            # Accessing port also validates its syntax and range.
            _ = url.port
            jwks = read_json(jwks_file)
            keys = jwks["keys"]
            if not isinstance(keys, list) or not 1 <= len(keys) <= 16:
                raise ValueError
            parsed = {}
            for entry in keys:
                if (
                    not isinstance(entry, dict)
                    or not {"kty", "kid", "n", "e"} <= entry.keys()
                    or not entry.keys() <= {"kty", "kid", "n", "e", "use", "alg", "key_ops"}
                    or entry["kty"] != "RSA"
                    or entry.get("use", "sig") != "sig"
                    or entry.get("alg", "RS256") != "RS256"
                    or entry.get("key_ops", ["verify"]) != ["verify"]
                    or not valid_identity(entry["kid"])
                    or entry["kid"] in parsed
                    or not isinstance(entry["n"], str)
                    or not isinstance(entry["e"], str)
                    or len(entry["n"]) > 700
                    or len(entry["e"]) > 10
                ):
                    raise ValueError
                public = RSAAlgorithm.from_jwk(entry)
                if not 2048 <= public.key_size <= 4096:
                    raise ValueError
                parsed[entry["kid"]] = public
        except Exception:
            raise ConfigurationError("Invalid issuer or public key configuration.") from None
        self.issuer = issuer
        self.resource = resource
        self._keys = parsed

    def verify(self, token: str) -> Principal | None:
        if len(token) > 8192:
            return None
        try:
            header = jwt.get_unverified_header(token)
            if (
                header.get("alg") != "RS256"
                or header.get("typ") not in ("at+jwt", "application/at+jwt")
                or not header.keys() <= {"alg", "typ", "kid"}
                or not valid_identity(header.get("kid"))
            ):
                return None
            claims = jwt.decode(
                token,
                self._keys[header["kid"]],
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=self.resource,
                options={
                    "require": ["iss", "aud", "sub", "exp", "iat", "jti", "client_id", "scope"],
                    "strict_aud": True,
                },
            )
            if (
                not all(valid_identity(claims[name]) for name in ("sub", "jti", "client_id"))
                or any(
                    type(claims[name]) is not int
                    for name in ("iat", "exp", "nbf")
                    if name in claims
                )
                or not 0 < claims["exp"] - claims["iat"] <= 600
            ):
                return None
            scope = claims["scope"]
            if not isinstance(scope, str) or len(scope) > 2048:
                return None
            scopes = frozenset(scope.split(" ")) if scope else frozenset()
            if not all(_SCOPE.fullmatch(item) for item in scopes):
                return None
        except (jwt.PyJWTError, KeyError, ValueError, TypeError, OverflowError, RecursionError):
            return None
        return Principal(
            self.issuer, cast(str, claims["sub"]), cast(str, claims["client_id"]), scopes
        )
