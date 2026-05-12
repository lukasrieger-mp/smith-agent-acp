"""Tests for AndersonFactory + FakeAndersonFactory."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    DiffReviewInput,
    Finding,
    PlanReviewInput,
    ReviewFindings,
    SpecReviewInput,
    TriageDecision,
    TriageInput,
)
from smith_acp.shared.anderson_factory import (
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
        assert isinstance(result, TriageDecision)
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
        assert isinstance(result, TriageDecision)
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
        assert factory.calls[0].key == "PRRT_x"

    def test_protocol_check(self) -> None:
        f: AndersonFactory = FakeAndersonFactory()
        assert f is not None


class TestFakeAndersonFactoryReviewMode:
    @pytest.mark.asyncio
    async def test_default_spec_returns_empty_findings(self) -> None:
        f = FakeAndersonFactory()
        result = await f.invoke(SpecReviewInput(
            mode="spec", artifact_path=Path("/r/s.md"),
            target_repo=Path("/r"), round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert result.findings == []

    @pytest.mark.asyncio
    async def test_default_plan_returns_empty_findings(self) -> None:
        f = FakeAndersonFactory()
        result = await f.invoke(PlanReviewInput(
            mode="plan", artifact_path=Path("/r/p.md"),
            target_repo=Path("/r"), round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert result.findings == []

    @pytest.mark.asyncio
    async def test_default_diff_returns_empty_findings(self) -> None:
        f = FakeAndersonFactory()
        result = await f.invoke(DiffReviewInput(
            mode="diff", git_range="HEAD~1...HEAD",
            target_repo=Path("/r"), worktree=Path("/r"), round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert result.findings == []

    @pytest.mark.asyncio
    async def test_register_review_returns_canned(self) -> None:
        f = FakeAndersonFactory()
        f.register_review(mode="spec", findings=ReviewFindings(
            mode="review",
            findings=[Finding(
                severity="high", confidence=90,
                location="x.md:1", issue="i", suggestion="s",
            )],
        ))
        result = await f.invoke(SpecReviewInput(
            mode="spec", artifact_path=Path("/r/s.md"),
            target_repo=Path("/r"), round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert len(result.findings) == 1

    @pytest.mark.asyncio
    async def test_register_review_queue_returns_in_order(self) -> None:
        f = FakeAndersonFactory()
        f.register_review_queue(mode="spec", findings_list=[
            ReviewFindings(mode="review", findings=[Finding(
                severity="high", confidence=90,
                location="x", issue="i", suggestion="s",
            )]),
            ReviewFindings(mode="review", findings=[]),
        ])
        r1 = await f.invoke(SpecReviewInput(
            mode="spec", artifact_path=Path("/r/s.md"),
            target_repo=Path("/r"), round=1,
        ))
        r2 = await f.invoke(SpecReviewInput(
            mode="spec", artifact_path=Path("/r/s.md"),
            target_repo=Path("/r"), round=2,
        ))
        assert isinstance(r1, ReviewFindings) and len(r1.findings) == 1
        assert isinstance(r2, ReviewFindings) and len(r2.findings) == 0
