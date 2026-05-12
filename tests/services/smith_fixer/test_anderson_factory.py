"""Tests for AndersonFactory + FakeAndersonFactory."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import TriageDecision, TriageInput
from smith_acp.services.smith_fixer.anderson_factory import (
    AndersonFactory,
    FakeAndersonFactory,
)


class TestFakeAndersonFactory:
    @pytest.mark.asyncio
    async def test_returns_canned_decision(self) -> None:
        factory = FakeAndersonFactory()
        factory.register_decision(
            thread_id="PRRT_x",
            decision=TriageDecision(mode="triage", decision="drop", reason="approved"),
        )

        result = await factory.invoke(TriageInput(
            mode="triage",
            thread_id="PRRT_x",
            finding_summary="x",
            proposed_action="dismiss-not-applicable",
            smith_reasoning="y",
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
        ))
        assert result.decision == "drop"

    @pytest.mark.asyncio
    async def test_default_decision_is_hold(self) -> None:
        """If no decision is pre-registered for a thread, default to hold (safety)."""
        factory = FakeAndersonFactory()
        result = await factory.invoke(TriageInput(
            mode="triage",
            thread_id="PRRT_unregistered",
            finding_summary="x",
            proposed_action="dismiss-not-applicable",
            smith_reasoning="y",
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
        ))
        assert result.decision == "hold"

    @pytest.mark.asyncio
    async def test_records_calls(self) -> None:
        factory = FakeAndersonFactory()
        await factory.invoke(TriageInput(
            mode="triage",
            thread_id="PRRT_x",
            finding_summary="x",
            proposed_action="dismiss-not-applicable",
            smith_reasoning="y",
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
        ))
        assert len(factory.calls) == 1
        assert factory.calls[0].thread_id == "PRRT_x"

    def test_protocol_check(self) -> None:
        f: AndersonFactory = FakeAndersonFactory()
        assert f is not None
