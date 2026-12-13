"""Durable, bounded local audit records with pseudonymized principals."""

import hashlib
import hmac
import json
import logging
import os
import stat
from datetime import UTC, datetime
from pathlib import Path

from lukowski_project_memory.logging import Event

from .tokens import Principal

_MAX_AUDIT_BYTES = 50 * 1024 * 1024


class AuditLog:
    def __init__(self, path: Path, key: bytes) -> None:
        self._path = path
        self._key = key
        self._warned = False
        # Probe the destination before allowing the HTTP listener to start.
        fd = self._open()
        os.close(fd)

    def principal_tag(self, principal: Principal) -> str:
        data = json.dumps([principal.issuer, principal.subject, principal.client_id]).encode()
        return hmac.new(self._key, b"principal\0" + data, hashlib.sha256).hexdigest()

    def write(
        self,
        request_id: str,
        actor: str | None,
        tool: str | None,
        outcome: str,
        *,
        duration_ms: int,
    ) -> None:
        line = (
            json.dumps(
                {
                    "timestamp": datetime.now(UTC).isoformat(),
                    "request_id": request_id,
                    "actor": actor,
                    "tool": tool,
                    "outcome": outcome,
                    "duration_ms": duration_ms,
                },
                separators=(",", ":"),
            ).encode()
            + b"\n"
        )
        fd = self._open()
        try:
            size = os.fstat(fd).st_size + len(line)
            if size > _MAX_AUDIT_BYTES:
                raise OSError("Audit capacity exhausted.")
            if os.write(fd, line) != len(line):
                raise OSError("Incomplete audit record.")
            os.fsync(fd)
            if size >= _MAX_AUDIT_BYTES * 0.9 and not self._warned:
                logging.getLogger(__name__).warning(Event.AUDIT_NEAR_CAPACITY)
                self._warned = True
        finally:
            os.close(fd)

    def _open(self) -> int:
        parent = os.open(self._path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            directory = os.fstat(parent)
            if directory.st_uid != os.getuid() or directory.st_mode & 0o077:
                raise OSError("Unsafe audit directory.")
            fd = os.open(
                self._path.name,
                os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK,
                0o600,
                dir_fd=parent,
            )
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_mode & 0o077
                or info.st_nlink != 1
            ):
                os.close(fd)
                raise OSError("Unsafe audit destination.")
            return fd
        finally:
            os.close(parent)
