"""A dependency-free example module for local protocol validation."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from pydantic import Field

from lukowski_project_memory.core.modules import Module
from lukowski_project_memory.core.tools import Payload, Tool

type Operand = Annotated[int, Field(ge=-1000, le=1000)]


class AddInput(Payload):
    left: Operand
    right: Operand


class AddOutput(Payload):
    total: Annotated[int, Field(ge=-2000, le=2000)]


async def add(arguments: AddInput) -> AddOutput:
    return AddOutput(total=arguments.left + arguments.right)


@asynccontextmanager
async def open_synthetic() -> AsyncIterator[tuple[Tool[AddInput, AddOutput]]]:
    yield (Tool("synthetic_add", "Add two bounded integers locally.", AddInput, AddOutput, add),)


SYNTHETIC_MODULE = Module("synthetic", open_synthetic)
