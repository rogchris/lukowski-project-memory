"""Per-request grant snapshots and bounded resource budgets."""

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from lukowski_project_memory.config import ConfigurationError

from .files import read_json
from .tokens import Principal, valid_identity


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True, frozen=True)

    subject: str
    client_id: str
    tools: Annotated[list[str], Field(max_length=32)]
    objects: Annotated[
        dict[str, Annotated[list[str], Field(max_length=128)]], Field(max_length=32)
    ] = Field(default_factory=dict)


_GRANTS = TypeAdapter(Annotated[list[Grant], Field(max_length=256)])


@dataclass(frozen=True)
class Permissions:
    tools: frozenset[str]
    objects: dict[str, frozenset[str]]


def load_grants(path: Path, known_tools: set[str]) -> dict[tuple[str, str], Permissions]:
    result = {}
    try:
        for grant in _GRANTS.validate_python(read_json(path)):
            identity = (grant.subject, grant.client_id)
            allowed = frozenset(grant.tools)
            if (
                not all(valid_identity(item) for item in identity)
                or identity in result
                or len(allowed) != len(grant.tools)
                or not allowed <= known_tools
                or not grant.objects.keys() <= allowed
            ):
                raise ValueError
            objects = {}
            for tool, keys in grant.objects.items():
                if len(set(keys)) != len(keys) or not all(valid_identity(key) for key in keys):
                    raise ValueError
                objects[tool] = frozenset(keys)
            result[identity] = Permissions(allowed, objects)
    except (ValidationError, ValueError):
        raise ConfigurationError("Invalid grant configuration.") from None
    return result


@dataclass(frozen=True)
class Access:
    principal: Principal
    permissions: Permissions
    actor: str
    started: float


@dataclass
class Bucket:
    remaining: float
    updated: float


class RateLimit:
    def __init__(self, per_minute: int, burst: int, max_keys: int = 1) -> None:
        self._refill = per_minute / 60
        self._burst = burst
        self._max_keys = max_keys
        self._buckets: dict[str, Bucket] = {}

    def take(self, key: str = "") -> bool:
        now = time.monotonic()
        bucket = self._buckets.get(key)
        if bucket is None:
            if len(self._buckets) >= self._max_keys:
                self._buckets = {
                    name: entry for name, entry in self._buckets.items() if now - entry.updated < 60
                }
            if len(self._buckets) >= self._max_keys:
                return False
            bucket = self._buckets[key] = Bucket(self._burst, now)
        bucket.remaining = min(
            self._burst, bucket.remaining + (now - bucket.updated) * self._refill
        )
        bucket.updated = now
        if bucket.remaining < 1:
            return False
        bucket.remaining -= 1
        return True
