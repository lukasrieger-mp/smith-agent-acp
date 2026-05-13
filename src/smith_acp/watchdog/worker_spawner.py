"""WorkerSpawner — abstraction over how the daemon launches workers.

Production: SubprocessWorkerSpawner uses asyncio.create_subprocess_exec
to spawn worker processes that bind an acp-sdk Server to an ephemeral
UDS. The daemon ACP-RPCs the input over UDS and awaits the outcome.

Tests: FakeWorkerSpawner runs a registered Python callable in-process.
"""
from __future__ import annotations

import asyncio
import sys
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Protocol

import httpx
from acp_sdk.client import Client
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


class WorkerSpawnTimeoutError(RuntimeError):
    """Worker subprocess did not bind the UDS within the timeout window."""


class WorkerRunError(RuntimeError):
    """Worker subprocess returned a non-zero exit or a malformed outcome."""


SubprocessExec = Callable[..., Awaitable[asyncio.subprocess.Process]]
AcpClientRun = Callable[[Path, str, BaseModel], Awaitable[BaseModel]]


def _outcome_for_role() -> dict[str, type[BaseModel]]:
    """Per-role outcome model lookup (lazy to avoid circular imports)."""
    from smith_acp.protocol import (
        FixerOutcome,
        ImplementTicketOutcome,
        ReviewFindings,
    )
    return {
        "smith-impl": ImplementTicketOutcome,
        "smith-fixer": FixerOutcome,
        # Anderson's true union is ReviewFindings | FixerReviewOutput;
        # only ReviewFindings is needed for the current production
        # callers (spec/plan/diff modes invoked over the subprocess
        # boundary). FixerReviewOutput is used in-process via
        # LocalAndersonFactory, not over UDS.
        "anderson": ReviewFindings,
    }


async def _default_acp_client_run(
    sock: Path, role: str, input: BaseModel,
) -> BaseModel:
    """Send the typed input to a worker over UDS; return the typed outcome."""
    transport = httpx.AsyncHTTPTransport(uds=str(sock))
    base_url = "http://localhost"
    async with httpx.AsyncClient(transport=transport, base_url=base_url) as http:
        client = Client(client=http, manage_client=False)
        run = await client.run_sync(input=input.model_dump_json(), agent=role)
        outcome_cls = _outcome_for_role()[role]
        if not run.output:
            raise WorkerRunError(f"worker returned no output for role {role!r}")
        raw = run.output[0].parts[0].content
        if raw is None:
            raise WorkerRunError(f"worker returned empty content for role {role!r}")
        return outcome_cls.model_validate_json(raw)


class SubprocessWorkerSpawner:
    """Production WorkerSpawner.

    Each .spawn() call:
      1. Mints an ephemeral UDS path under `socket_dir`.
      2. Spawns `python -m smith_acp.worker --role <role> --socket <sock>`.
      3. Polls until the UDS file exists (up to socket_wait_timeout).
      4. ACP-RPCs the input via `acp_client_run`; awaits the outcome.
      5. Waits for the subprocess to exit; raises WorkerRunError on
         non-zero exit.

    `subprocess_exec` and `acp_client_run` are injected so tests can
    stub the subprocess + ACP transport without mocking asyncio
    internals.
    """

    def __init__(
        self,
        *,
        socket_dir: Path,
        subprocess_exec: SubprocessExec | None = None,
        acp_client_run: AcpClientRun | None = None,
        socket_wait_timeout: float = 10.0,
    ) -> None:
        self._socket_dir = socket_dir
        self._exec: SubprocessExec = (
            subprocess_exec or asyncio.create_subprocess_exec
        )
        self._acp_run: AcpClientRun = acp_client_run or _default_acp_client_run
        self._socket_wait_timeout = socket_wait_timeout

    async def spawn(self, *, role: str, input: BaseModel) -> BaseModel:
        self._socket_dir.mkdir(parents=True, exist_ok=True)
        sock = self._socket_dir / f"{uuid.uuid4().hex}.sock"
        proc = await self._exec(
            sys.executable, "-m", "smith_acp.worker",
            "--role", role, "--socket", str(sock),
        )
        try:
            await self._wait_for_socket(sock)
            outcome = await self._acp_run(sock, role, input)
            await proc.wait()
            if proc.returncode != 0:
                raise WorkerRunError(
                    f"worker exited with returncode {proc.returncode}"
                )
            return outcome
        finally:
            sock.unlink(missing_ok=True)

    async def _wait_for_socket(self, sock: Path) -> None:
        elapsed = 0.0
        step = 0.05
        while elapsed < self._socket_wait_timeout:
            if sock.exists():
                return
            await asyncio.sleep(step)
            elapsed += step
        raise WorkerSpawnTimeoutError(
            f"worker did not bind {sock} within {self._socket_wait_timeout}s"
        )
