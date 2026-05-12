"""Tests for review_plan — Anderson plan-mode handler."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding, PlanReviewInput, ReviewFindings
from smith_acp.services.anderson.plan_mode import (
    _RawFinding,  # pyright: ignore[reportPrivateUsage]
    _RawReview,  # pyright: ignore[reportPrivateUsage]
    review_plan,
)
from smith_acp.shared import FakeLlmClient


class TestReviewPlan:
    @pytest.mark.asyncio
    async def test_returns_filtered_findings(self, tmp_path: Path) -> None:
        plan = tmp_path / "plan.md"
        plan.write_text("# plan")
        msg = PlanReviewInput(
            mode="plan",
            artifact_path=plan,
            target_repo=tmp_path,
            round=1,
        )
        canned = _RawReview(findings=[
            _RawFinding(
                severity="high",
                confidence=90,
                location="task 3",
                issue="missing test",
                suggestion="add",
            ),
            # filtered (conf < 80)
            _RawFinding(
                severity="low", confidence=70, location="task 5", issue="x", suggestion="y",
            ),
        ])
        llm = FakeLlmClient(call_script=[("plan", canned)])
        result = await review_plan(msg, llm)
        assert isinstance(result, ReviewFindings)
        assert len(result.findings) == 1
        assert result.findings[0].confidence == 90
        assert isinstance(result.findings[0], Finding)

    @pytest.mark.asyncio
    async def test_empty_findings_passes_through(self, tmp_path: Path) -> None:
        plan = tmp_path / "plan.md"
        plan.write_text("# plan content")
        msg = PlanReviewInput(
            mode="plan",
            artifact_path=plan,
            target_repo=tmp_path,
            round=1,
        )
        llm = FakeLlmClient(call_script=[("plan", _RawReview(findings=[]))])
        result = await review_plan(msg, llm)
        assert result.findings == []
