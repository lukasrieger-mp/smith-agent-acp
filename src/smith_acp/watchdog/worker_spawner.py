"""WorkerSpawner — abstraction over how the daemon launches workers.

Production (Phase 2.x): SubprocessWorkerSpawner uses asyncio.create_subprocess_exec
to spawn worker processes that speak ACP over ephemeral UDS.

Tests: FakeWorkerSpawner runs a registered Python callable in-process.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict


class WorkerSpawner(Protocol):
    """Abstract worker-spawn surface that the dispatcher depends on."""

    async def spawn(self, *, role: str, input: BaseModel) -> BaseModel:
        ...


class _SpawnCall(BaseModel):
    """One recorded spawn invocation, for test assertions."""
    model_config = ConfigDict(frozen=True)

    role: str
    input_kind: str


class FakeWorkerSpawner:
    """Test double — register a callable per role; .spawn() calls it synchronously."""

    def __init__(self) -> None:
        self._callables: dict[str, Callable[[BaseModel], BaseModel]] = {}
        self.calls: list[_SpawnCall] = []

    def register(self, role: str, callable_: Callable[[Any], BaseModel]) -> None:
        self._callables[role] = callable_

    async def spawn(self, *, role: str, input: BaseModel) -> BaseModel:
        if role not in self._callables:
            raise KeyError(f"no spawn callable for role {role!r}")
        self.calls.append(_SpawnCall(role=role, input_kind=type(input).__name__))
        return self._callables[role](input)
