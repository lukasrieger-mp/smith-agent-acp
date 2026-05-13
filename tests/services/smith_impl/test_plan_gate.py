"""Tests for gate_plan."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding, ReviewFindings
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.services.smith_impl.plan_gate import gate_plan
from smith_acp.services.smith_impl.plan_session import (
    _PlanSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.shared import FakeLlmClient
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _finding() -> Finding:
    return Finding(
        severity="high",
        confidence=90,
        location="docs/plan.md",
        issue="task 3 missing test step",
        suggestion="add a failing-test step before the implementation step",
    )


class TestGatePlan:
    @pytest.mark.asyncio
    async def test_one_round_returns_plan_path(self, tmp_path: Path) -> None:
        plan_path = tmp_path / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _PlanSessionOutput(artifact_path=str(plan_path))),
        ])
        anderson = FakeAndersonFactory()
        result = await gate_plan(
            spec_path=tmp_path / "spec.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            llm=llm,
            anderson_factory=anderson,
        )
        assert result == plan_path

    @pytest.mark.asyncio
    async def test_two_rounds_high_then_empty_returns_after_revision(
        self, tmp_path: Path,
    ) -> None:
        plan_path = tmp_path / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _PlanSessionOutput(artifact_path=str(plan_path))),
            ("Anderson's findings", _PlanSessionOutput(artifact_path=str(plan_path))),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review_queue(
            mode="plan",
            findings_list=[
                ReviewFindings(mode="review", findings=[_finding()]),
                ReviewFindings(mode="review", findings=[]),
            ],
        )
        result = await gate_plan(
            spec_path=tmp_path / "spec.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            llm=llm,
            anderson_factory=anderson,
        )
        assert result == plan_path
        assert len(llm.session_calls) == 2

    @pytest.mark.asyncio
    async def test_three_rounds_still_high_raises_stuck(
        self, tmp_path: Path,
    ) -> None:
        plan_path = tmp_path / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _PlanSessionOutput(artifact_path=str(plan_path))),
            ("Anderson's findings", _PlanSessionOutput(artifact_path=str(plan_path))),
            ("Anderson's findings", _PlanSessionOutput(artifact_path=str(plan_path))),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="plan",
            findings=ReviewFindings(mode="review", findings=[_finding()]),
        )
        with pytest.raises(GateStuckError) as exc_info:
            await gate_plan(
                spec_path=tmp_path / "spec.md",
                ticket_key="APP-1",
                target_repo=tmp_path,
                llm=llm,
                anderson_factory=anderson,
            )
        assert exc_info.value.gate == "plan"
