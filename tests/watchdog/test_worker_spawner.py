"""Tests for WorkerSpawner Protocol + FakeWorkerSpawner."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    FixerOutcome,
    FixPrRoundInput,
    ImplementTicketInput,
    ImplementTicketOutcome,
)
from smith_acp.watchdog.worker_spawner import FakeWorkerSpawner, WorkerSpawner


class TestFakeWorkerSpawner:
    @pytest.mark.asyncio
    async def test_dispatches_impl_to_registered_callable(self) -> None:
        canned = ImplementTicketOutcome(result="success", pr_url="https://x/pr/1")
        spawner = FakeWorkerSpawner()
        spawner.register("smith-impl", lambda _input: canned)

        result = await spawner.spawn(
            role="smith-impl",
            input=ImplementTicketInput(
                ticket_key="APP-1",
                target_repo=Path("/r"),
                branch="b",
                worktree=Path("/r/wt"),
            ),
        )
        assert result == canned

    @pytest.mark.asyncio
    async def test_dispatches_fixer(self) -> None:
        canned = FixerOutcome(result="converged", fix_count=0, dismiss_count=2)
        spawner = FakeWorkerSpawner()
        spawner.register("smith-fixer", lambda _input: canned)

        result = await spawner.spawn(
            role="smith-fixer",
            input=FixPrRoundInput(
                pr_number=42,
                branch="b",
                target_repo=Path("/r"),
                worktree=Path("/r/wt"),
            ),
        )
        assert result == canned

    @pytest.mark.asyncio
    async def test_unregistered_role_raises(self) -> None:
        spawner = FakeWorkerSpawner()
        with pytest.raises(KeyError, match="no spawn callable for role"):
            await spawner.spawn(
                role="anderson",
                input=ImplementTicketInput(
                    ticket_key="APP-1",
                    target_repo=Path("/r"),
                    branch="b",
                    worktree=Path("/r/wt"),
                ),
            )

    @pytest.mark.asyncio
    async def test_records_calls(self) -> None:
        spawner = FakeWorkerSpawner()
        spawner.register("smith-impl", lambda _: ImplementTicketOutcome(result="success"))

        await spawner.spawn(
            role="smith-impl",
            input=ImplementTicketInput(
                ticket_key="APP-1",
                target_repo=Path("/r"),
                branch="b",
                worktree=Path("/r/wt"),
            ),
        )
        assert len(spawner.calls) == 1
        assert spawner.calls[0].role == "smith-impl"

    def test_protocol_runtime_check(self) -> None:
        spawner: WorkerSpawner = FakeWorkerSpawner()
        assert spawner is not None
