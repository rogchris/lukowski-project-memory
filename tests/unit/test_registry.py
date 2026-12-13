import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import Any

import pytest
from pydantic import ConfigDict

from lukowski_project_memory.core.modules import Core, LifecycleError, Module
from lukowski_project_memory.core.tools import (
    Outcome,
    RegistrationError,
    RequestContext,
    Tool,
    ToolRegistry,
)
from lukowski_project_memory.modules.synthetic import SYNTHETIC_MODULE, AddInput, AddOutput, add

ADD = Tool("test_add", "Add two integers.", AddInput, AddOutput, add)
CONTEXT = RequestContext.create("synthetic-version")
ARGUMENTS = {"left": 1, "right": 4}


class InvalidSchema(AddInput):
    model_config = ConfigDict(json_schema_extra={"required": "synthetic-malformed-schema"})


def test_duplicate_tool_names_are_rejected() -> None:
    with pytest.raises(RegistrationError, match="Duplicate tool name"):
        ToolRegistry([ADD, ADD])


def test_invalid_tool_schema_is_rejected_without_raw_details() -> None:
    with pytest.raises(RegistrationError, match=r"^Invalid tool schema\.$"):
        ToolRegistry([replace(ADD, input_model=InvalidSchema)])


def test_duplicate_module_names_are_rejected() -> None:
    with pytest.raises(RegistrationError, match="duplicate module name"):
        Core([SYNTHETIC_MODULE, SYNTHETIC_MODULE])


def test_disabled_module_is_not_initialized_or_exposed() -> None:
    def must_not_open():
        pytest.fail("Disabled module factory ran")

    async def run() -> None:
        async with Core([Module("disabled", must_not_open)]).lifespan() as registry:
            assert registry.list_tools(CONTEXT) == []
            result = await registry.call(CONTEXT, ADD.name, ARGUMENTS)
            assert result.code is Outcome.UNKNOWN_TOOL

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["initialization", "duplicate"])
def test_failed_start_rolls_back_and_can_retry(failure: str) -> None:
    operations: list[str] = []
    attempts = 0

    @asynccontextmanager
    async def first() -> AsyncIterator[list[Tool[AddInput, AddOutput]]]:
        operations.append("open first")
        try:
            yield [ADD]
        finally:
            operations.append("close first")

    @asynccontextmanager
    async def second() -> AsyncIterator[list[Tool[AddInput, AddOutput]]]:
        nonlocal attempts
        attempts += 1
        operations.append("open second")
        try:
            if attempts == 1 and failure == "initialization":
                raise RuntimeError("synthetic-private-exception")
            yield [ADD] if attempts == 1 else [replace(ADD, name="second_add")]
        finally:
            operations.append("close second")

    async def run() -> None:
        core = Core([Module("first", first), Module("second", second)], ("first", "second"))
        error = LifecycleError if failure == "initialization" else RegistrationError
        with pytest.raises(error) as failure_info:
            async with core.lifespan():
                pytest.fail("Failed registry was published")
        assert "synthetic-private" not in str(failure_info.value)
        assert not core.ready
        async with core.lifespan() as registry:
            assert core.ready
            assert len(registry.list_tools(CONTEXT)) == 2
        assert not core.ready

    asyncio.run(run())
    assert operations == ["open first", "open second", "close second", "close first"] * 2


def test_access_and_outcomes_are_injected_without_forwarding_payloads() -> None:
    observed: list[tuple[str | None, Outcome]] = []
    handler_calls = 0

    async def handler(payload: AddInput) -> AddOutput:
        nonlocal handler_calls
        handler_calls += 1
        return await add(payload)

    def can_access(context: RequestContext, name: str) -> bool:
        return context.protocol_version == "allowed" and name == ADD.name

    def observe(_: RequestContext, name: str | None, outcome: Outcome) -> None:
        observed.append((name, outcome))

    async def run() -> None:
        registry = ToolRegistry(
            [replace(ADD, handler=handler)], can_access=can_access, on_outcome=observe
        )
        assert registry.list_tools(CONTEXT) == []
        assert (await registry.call(CONTEXT, ADD.name, ARGUMENTS)).code is Outcome.UNKNOWN_TOOL
        assert handler_calls == 0
        allowed = RequestContext.create("allowed")
        result = await registry.call(allowed, ADD.name, ARGUMENTS)
        assert result.data == {"total": 5}

    asyncio.run(run())
    assert handler_calls == 1
    assert observed == [(ADD.name, Outcome.UNKNOWN_TOOL), (ADD.name, Outcome.OK)]


def test_invalid_constructed_result_is_revalidated() -> None:
    async def malformed(_: AddInput) -> AddOutput:
        return AddOutput.model_construct(total=2001)

    async def run() -> None:
        registry = ToolRegistry([replace(ADD, handler=malformed)])
        result = await registry.call(CONTEXT, ADD.name, ARGUMENTS)
        assert result.code is Outcome.INVALID_RESULT
        assert result.data is None

    asyncio.run(run())


def test_result_schema_does_not_fetch_remote_references() -> None:
    class ExternalSchema(AddOutput):
        model_config = ConfigDict(json_schema_extra={"$ref": "https://synthetic.invalid/schema"})

    async def result(_: AddInput) -> ExternalSchema:
        return ExternalSchema(total=1)

    async def run() -> None:
        registry = ToolRegistry(
            [Tool("test_ref", "Synthetic result.", AddInput, ExternalSchema, result)]
        )
        call = await registry.call(CONTEXT, "test_ref", ARGUMENTS)
        assert call.code is Outcome.INVALID_RESULT

    asyncio.run(run())


@pytest.mark.parametrize("hook", ["access", "observer"])
def test_hook_failures_are_safe(hook: str) -> None:
    def fail(*_: Any) -> Any:
        raise RuntimeError("synthetic-private-hook-failure")

    async def run() -> None:
        registry = ToolRegistry(
            [ADD],
            can_access=fail if hook == "access" else None,
            on_outcome=fail if hook == "observer" else None,
        )
        result = await registry.call(CONTEXT, ADD.name, ARGUMENTS)
        assert result.code is (Outcome.UNKNOWN_TOOL if hook == "access" else Outcome.TOOL_FAILED)
        assert result.data is None

    asyncio.run(run())


def test_injected_module_context_can_supply_a_dependency() -> None:
    class Calculator:
        multiplier = 2

    @asynccontextmanager
    async def open_module() -> AsyncIterator[tuple[Tool[AddInput, AddOutput]]]:
        service = Calculator()

        async def handler(payload: AddInput) -> AddOutput:
            return AddOutput(total=(payload.left + payload.right) * service.multiplier)

        yield (replace(ADD, handler=handler),)

    async def run() -> None:
        async with Core([Module("injected", open_module)], ("injected",)).lifespan() as registry:
            result = await registry.call(CONTEXT, ADD.name, ARGUMENTS)
            assert result.data == {"total": 10}

    asyncio.run(run())
