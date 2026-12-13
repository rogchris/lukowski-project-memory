"""Signed short-lived continuations bound to actor, filters and mailbox generation."""

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass

from .imap import MAX_UID

_TTL = 300


class InvalidCursor(Exception):
    """A continuation cannot be reused for this query."""


@dataclass(frozen=True)
class Position:
    uidvalidity: int
    upper: int
    expires: int


class Cursors:
    def __init__(self, key: bytes) -> None:
        self._key = key

    def _mac(self, prefix: bytes, value: bytes) -> bytes:
        return hmac.digest(self._key, prefix + value, hashlib.sha256)

    def binding(self, actor: str, query: str, unread: bool) -> str:
        payload = json.dumps([actor, query, unread], separators=(",", ":")).encode()
        return self._mac(b"query\0", payload).hex()

    def start(self, uidvalidity: int, upper: int) -> Position:
        return Position(uidvalidity, upper, int(time.time()) + _TTL)

    def encode(self, position: Position, binding: str) -> str:
        data = json.dumps(
            [position.uidvalidity, position.upper, position.expires, binding]
        ).encode()
        mac = self._mac(b"cursor\0", data)
        return base64.urlsafe_b64encode(mac + data).decode().rstrip("=")

    def decode(self, token: str, binding: str) -> Position:
        try:
            packed = base64.b64decode(
                token + "=" * (-len(token) % 4), altchars=b"-_", validate=True
            )
            if base64.urlsafe_b64encode(packed).decode().rstrip("=") != token:
                raise ValueError
            mac, data = packed[:32], packed[32:]
            if not hmac.compare_digest(mac, self._mac(b"cursor\0", data)):
                raise ValueError
            generation, upper, expires, saved_binding = json.loads(data)
            if (
                any(type(value) is not int for value in (generation, upper, expires))
                or not 1 <= generation <= MAX_UID
                or not 1 <= upper <= MAX_UID
                or not int(time.time()) < expires <= int(time.time()) + _TTL
                or not hmac.compare_digest(saved_binding, binding)
            ):
                raise ValueError
            return Position(generation, upper, expires)
        except (ValueError, TypeError):
            raise InvalidCursor from None
