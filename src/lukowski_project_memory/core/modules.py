"""Initialize enabled modules atomically and release them in reverse order."""

from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from typing import Any

from .tools import (
    AccessCheck,
    BeforeCall,
    ObjectAccessCheck,
    OutcomeObserver,
    RegistrationError,
    Tool,
    ToolRegistry,
)


@dataclass(frozen=True)
class Module:
    name: str
    open: Callable[[], AbstractAsyncContextManager[Iterable[Tool[Any, Any]]]]


class LifecycleError(RuntimeError):
    """Module startup or teardown failed."""


class Core:
    def __init__(
        self,
        modules: Iterable[Module],
        enabled: tuple[str, ...] = (),
        *,
        tool_timeout: float = 12.0,
        can_access: AccessCheck | None = None,
        on_outcome: OutcomeObserver | None = None,
        before_call: BeforeCall | None = None,
        can_access_object: ObjectAccessCheck | None = None,
    ) -> None:
        catalog: dict[str, Module] = {}
        for module in modules:
            if not module.name or module.name in catalog:
                raise RegistrationError("Invalid or duplicate module name.")
            catalog[module.name] = module
        if len(set(enabled)) != len(enabled) or not all(name in catalog for name in enabled):
            raise RegistrationError("Invalid enabled module list.")
        self._enabled = tuple(catalog[name] for name in enabled)
        self._tool_timeout = tool_timeout
        self._can_access = can_access
        self._on_outcome = on_outcome
        self._before_call = before_call
        self._can_access_object = can_access_object
        self._running = False
        self._ready = False

    @property
    def ready(self) -> bool:
        return self._ready

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[ToolRegistry]:
        if self._running:
            raise LifecycleError("The core is already running.")
        self._running = True
        try:
            async with AsyncExitStack() as stack:
                tools: list[Tool[Any, Any]] = []
                for module in self._enabled:
                    tools.extend(await stack.enter_async_context(module.open()))
                registry = ToolRegistry(
                    tools,
                    timeout=self._tool_timeout,
                    can_access=self._can_access,
                    on_outcome=self._on_outcome,
                    before_call=self._before_call,
                    can_access_object=self._can_access_object,
                )
                self._ready = True
                try:
                    yield registry
                finally:
                    self._ready = False
        except RegistrationError:
            raise
        except Exception:
            raise LifecycleError("The core lifecycle failed.") from None
        finally:
            self._running = False
