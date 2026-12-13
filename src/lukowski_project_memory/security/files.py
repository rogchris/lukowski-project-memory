"""Read bounded operator files without following a final symlink."""

import json
import os
import stat
from pathlib import Path
from typing import Any

from lukowski_project_memory.config import ConfigurationError


def read_private(path: Path, limit: int) -> bytes:
    try:
        # Non-blocking open prevents a misconfigured FIFO from hanging startup.
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_mode & 0o077
                or info.st_nlink != 1
            ):
                raise ValueError
            content = stream.read(limit + 1)
            if len(content) > limit:
                raise ValueError
            return content
    except (OSError, ValueError):
        raise ConfigurationError("Invalid private security file.") from None


def read_json(path: Path, limit: int = 64 * 1024) -> Any:
    try:
        return json.loads(read_private(path, limit), object_pairs_hook=_unique_object)
    except (ValueError, RecursionError):
        raise ConfigurationError("Invalid security document.") from None


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result
