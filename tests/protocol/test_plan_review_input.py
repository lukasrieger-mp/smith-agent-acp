"""Tests for PlanReviewInput."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import PlanReviewInput


class TestPlanReviewInput:
    def test_distinct_from_spec(self) -> None:
        plan = PlanReviewInput(
            mode="plan",
            artifact_path=Path("/repos/x/docs/plan.md"),
            target_repo=Path("/repos/x"),
            round=1,
        )
        assert plan.mode == "plan"
