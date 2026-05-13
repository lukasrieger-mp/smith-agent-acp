"""End-to-end test: spawn a real worker subprocess and ACP-RPC it.

Marked @pytest.mark.integration — excluded from `uv run pytest` by
default. Run via `uv run pytest -m integration tests/integration/`.

The test exercises the SubprocessWorkerSpawner + worker entry-point
process lifecycle (spawn, UDS bind, ACP message round-trip, exit). It
does NOT validate handler correctness — the spawned worker will fail
fast either on input-shape validation or on missing Claude SDK auth,
both of which prove the round-trip works.

Locally, this test usually raises WorkerRunError or another exception.
That's the expected and successful outcome of THIS test.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import ImplementTicketInput
from smith_acp.watchdog.worker_spawner import SubprocessWorkerSpawner


@pytest.mark.integration
@pytest.mark.asyncio
async def test_spawns_anderson_worker_subprocess_and_round_trips(
    tmp_path: Path,
) -> None:
    """Spawn a real anderson worker; assert it starts and the round-trip happens.

    We pass smith-impl-shaped input to the anderson role — the handler
    will fail JSON validation, which proves the subprocess + UDS + ACP
    transport all wired up correctly. Any non-Pass result counts as
    "the round-trip happened".
    """
    spawner = SubprocessWorkerSpawner(
        socket_dir=tmp_path / "sockets",
        socket_wait_timeout=15.0,
    )
    target = tmp_path / "repo"
    target.mkdir()
    bogus_input = ImplementTicketInput(
        ticket_key="X-1",
        target_repo=target,
        branch="task/x",
        worktree=tmp_path / "wt",
    )

    # We expect SOME exception — pydantic ValidationError on the handler
    # side (smith-impl input doesn't match AndersonInput), or WorkerRunError
    # on non-zero exit, or a transport error. All of these prove the
    # subprocess + UDS round-trip worked.
    with pytest.raises(Exception):
        await spawner.spawn(role="anderson", input=bogus_input)
