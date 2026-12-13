"""Typed declarations and the central dispatch boundary."""

import asyncio
import json
import re
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Any
from uuid import uuid4

from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict
from referencing import Registry

_TOOL_NAME = re.compile(r"[A-Za-z0-9_.-]{1,128}")
_MAX_RESULT_BYTES = 60 * 1024


class RegistrationError(RuntimeError):
    """A module or tool declaration is invalid."""


class Payload(BaseModel):
    """Object-shaped, strictly validated tool inputs and outputs."""

    model_config = ConfigDict(
        extra="forbid", strict=True, hide_input_in_errors=True, allow_inf_nan=False
    )


@dataclass(frozen=True)
class Tool[Input: Payload, Output: Payload]:
    name: str
    description: str
    input_model: type[Input]
    output_model: type[Output]
    handler: Callable[[Input], Awaitable[Output]]
    object_key: Callable[[Input], str] | None = None
    read_only: bool = True
    idempotent: bool = False


@dataclass(frozen=True)
class RegisteredTool:
    tool: Tool[Any, Any]
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    output_validator: Draft202012Validator


@dataclass(frozen=True)
class RequestContext:
    request_id: str
    protocol_version: str

    @classmethod
    def create(cls, protocol_version: str) -> "RequestContext":
        return cls(request_id=uuid4().hex, protocol_version=protocol_version)


class Outcome(StrEnum):
    OK = "OK"
    UNKNOWN_TOOL = "UNKNOWN_TOOL"
    INVALID_ARGUMENTS = "INVALID_ARGUMENTS"
    IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"
    INVALID_RESULT = "INVALID_RESULT"
    TOOL_FAILED = "TOOL_FAILED"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"
    NOT_FOUND = "NOT_FOUND"
    UPSTREAM_UNAVAILABLE = "UPSTREAM_UNAVAILABLE"
    LIMIT_EXCEEDED = "LIMIT_EXCEEDED"
    CURSOR_INVALID = "CURSOR_INVALID"
    ATTACHMENT_UNSUPPORTED = "ATTACHMENT_UNSUPPORTED"


class ToolFailure(Exception):
    """A module explicitly emits a fixed public error code."""

    def __init__(self, code: Outcome) -> None:
        if code not in {
            Outcome.UNKNOWN_TOOL,
            Outcome.INVALID_ARGUMENTS,
            Outcome.IDEMPOTENCY_CONFLICT,
            Outcome.NOT_FOUND,
            Outcome.UPSTREAM_UNAVAILABLE,
            Outcome.LIMIT_EXCEEDED,
            Outcome.CURSOR_INVALID,
            Outcome.ATTACHMENT_UNSUPPORTED,
        }:
            raise ValueError("Invalid module error code.")
        self.code = code
        super().__init__(code.value)


type AccessCheck = Callable[[RequestContext, str], bool]
type ObjectAccessCheck = Callable[[RequestContext, str, str], bool]
type BeforeCall = Callable[[RequestContext, str], None]
type OutcomeObserver = Callable[[RequestContext, str | None, Outcome], None]


@dataclass(frozen=True)
class DispatchResult:
    code: Outcome
    data: dict[str, Any] | None = None


class ToolRegistry:
    def __init__(
        self,
        tools: Iterable[Tool[Any, Any]],
        *,
        timeout: float = 12.0,
        can_access: AccessCheck | None = None,
        on_outcome: OutcomeObserver | None = None,
        before_call: BeforeCall | None = None,
        can_access_object: ObjectAccessCheck | None = None,
    ) -> None:
        entries: dict[str, RegisteredTool] = {}
        for tool in tools:
            if not isinstance(tool.name, str) or not _TOOL_NAME.fullmatch(tool.name):
                raise RegistrationError("Invalid tool name.")
            if tool.name in entries:
                raise RegistrationError("Duplicate tool name.")
            if not isinstance(tool.description, str) or not tool.description.strip():
                raise RegistrationError("Missing tool description.")
            if not callable(tool.handler):
                raise RegistrationError("Missing tool handler.")
            output_schema = _object_schema(tool.output_model, mode="serialization")
            entries[tool.name] = RegisteredTool(
                tool,
                _object_schema(tool.input_model, mode="validation"),
                output_schema,
                Draft202012Validator(output_schema, registry=Registry()),
            )
        self._entries: Mapping[str, RegisteredTool] = MappingProxyType(entries)
        self._timeout = timeout
        self._can_access = can_access
        self._on_outcome = on_outcome
        self._before_call = before_call
        self._can_access_object = can_access_object

    def list_tools(self, context: RequestContext) -> list[RegisteredTool]:
        return [entry for name, entry in self._entries.items() if self._allowed(context, name)]

    def _allowed(self, context: RequestContext, name: str) -> bool:
        try:
            return self._can_access is None or self._can_access(context, name) is True
        except Exception:
            return False

    async def call(
        self, context: RequestContext, name: str, arguments: dict[str, Any]
    ) -> DispatchResult:
        entry = self._entries.get(name)
        try:
            result = await self._execute(context, entry, arguments)
        except asyncio.CancelledError:
            self._observe(context, entry, Outcome.CANCELLED)
            raise
        if not self._observe(context, entry, result.code):
            return DispatchResult(Outcome.TOOL_FAILED)
        return result

    def _observe(
        self, context: RequestContext, entry: RegisteredTool | None, outcome: Outcome
    ) -> bool:
        if self._on_outcome is not None:
            try:
                self._on_outcome(context, entry.tool.name if entry else None, outcome)
            except Exception:
                return False
        return True

    async def _execute(
        self, context: RequestContext, entry: RegisteredTool | None, arguments: dict[str, Any]
    ) -> DispatchResult:
        if entry is None or not self._allowed(context, entry.tool.name):
            return DispatchResult(Outcome.UNKNOWN_TOOL)
        tool = entry.tool
        try:
            payload = tool.input_model.model_validate_json(
                json.dumps(arguments, allow_nan=False), strict=True, extra="forbid"
            )
        except Exception:
            return DispatchResult(Outcome.INVALID_ARGUMENTS)
        if tool.object_key is not None:
            try:
                allowed = (
                    self._can_access_object is not None
                    and self._can_access_object(context, tool.name, tool.object_key(payload))
                    is True
                )
            except Exception:
                allowed = False
            if not allowed:
                return DispatchResult(Outcome.UNKNOWN_TOOL)
        if self._before_call is not None:
            try:
                self._before_call(context, tool.name)
            except Exception:
                return DispatchResult(Outcome.TOOL_FAILED)
        deadline = asyncio.timeout(self._timeout)
        try:
            async with deadline:
                output = await tool.handler(payload)
        except ToolFailure as failure:
            return DispatchResult(failure.code)
        except TimeoutError:
            return DispatchResult(Outcome.TIMEOUT if deadline.expired() else Outcome.TOOL_FAILED)
        except Exception:
            return DispatchResult(Outcome.TOOL_FAILED)
        if deadline.expired():
            return DispatchResult(Outcome.TIMEOUT)
        try:
            if type(output) is not tool.output_model:
                return DispatchResult(Outcome.INVALID_RESULT)
            fields = output.model_dump(
                mode="python", by_alias=False, round_trip=True, warnings="error"
            )
            validated = tool.output_model.model_validate(
                fields, strict=True, extra="forbid", by_name=True, by_alias=False
            )
            data = validated.model_dump(mode="json", by_alias=True, warnings="error")
            if not isinstance(data, dict):
                return DispatchResult(Outcome.INVALID_RESULT)
            entry.output_validator.validate(data)
            encoded = json.dumps(data, ensure_ascii=True, allow_nan=False).encode()
            if len(encoded) > _MAX_RESULT_BYTES:
                return DispatchResult(Outcome.INVALID_RESULT)
        except Exception:
            return DispatchResult(Outcome.INVALID_RESULT)
        return DispatchResult(Outcome.OK, data)


def _object_schema(model: type[Payload], *, mode: str) -> dict[str, Any]:
    try:
        if not issubclass(model, Payload):
            raise TypeError
        schema = model.model_json_schema(mode=mode)
        if schema.get("type") != "object":
            raise ValueError
        Draft202012Validator.check_schema(schema)
        # Reject schemas that cannot be serialized onto the wire.
        json.dumps(schema, allow_nan=False)
    except Exception:
        raise RegistrationError("Invalid tool schema.") from None
    return schema
