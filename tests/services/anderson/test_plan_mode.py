"""Tests for review_plan — Anderson plan-mode handler."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding, PlanReviewInput, ReviewFindings
from smith_acp.services.anderson.plan_mode import review_plan
from smith_acp.shared import FakeLlmClient


def _plan_input(tmp_path: Path) -> PlanReviewInput:
    plan = tmp_path / "plan.md"
    plan.write_text("# plan content")
    return PlanReviewInput(
        mode="plan",
        artifact_path=plan,
        target_repo=tmp_path,
        round=1,
    )


class TestReviewPlan:
    @pytest.mark.asyncio
    async def test_returns_canned_findings(self, tmp_path: Path) -> None:
        canned = ReviewFindings(
            mode="review",
            findings=[
                Finding(
                    severity="high", confidence=90,
                    location="task 3", issue="missing test", suggestion="add",
                ),
            ],
        )
        llm = FakeLlmClient(agentic_session_script=[("Review the plan at", canned)])
        result = await review_plan(_plan_input(tmp_path), llm)
        assert isinstance(result, ReviewFindings)
        assert len(result.findings) == 1
        assert result.findings[0].confidence == 90

    @pytest.mark.asyncio
    async def test_empty_findings_passes_through(self, tmp_path: Path) -> None:
        canned = ReviewFindings(mode="review", findings=[])
        llm = FakeLlmClient(agentic_session_script=[("Review the plan at", canned)])
        result = await review_plan(_plan_input(tmp_path), llm)
        assert result.findings == []

    @pytest.mark.asyncio
    async def test_uses_run_agentic_session_not_call(self, tmp_path: Path) -> None:
        """Verify plan_mode uses run_agentic_session, not call."""
        canned = ReviewFindings(mode="review", findings=[])
        llm = FakeLlmClient(agentic_session_script=[("Review the plan", canned)])
        await review_plan(_plan_input(tmp_path), llm)
        assert len(llm.session_calls) == 1
        assert len(llm.calls) == 0
