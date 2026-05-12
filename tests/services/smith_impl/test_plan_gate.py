"""Tests for gate_plan."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.plan_gate import gate_plan
from smith_acp.services.smith_impl.revise_artifact import FakeReviseArtifact
from smith_acp.shared import FakeSkillRunner
from smith_acp.shared.anderson_factory import FakeAndersonFactory


class TestGatePlan:
    @pytest.mark.asyncio
    async def test_invokes_writing_plans_and_returns_converged_path(
        self, tmp_path: Path,
    ) -> None:
        spec = tmp_path / "spec.md"
        spec.write_text("# spec")
        plan = tmp_path / "plan.md"
        plan.write_text("# plan")

        runner = FakeSkillRunner(script=[("superpowers:writing-plans", plan)])
        anderson = FakeAndersonFactory()

        result = await gate_plan(
            spec_path=spec,
            target_repo=tmp_path,
            skill_runner=runner,
            anderson_factory=anderson,
            reviser=FakeReviseArtifact(),
        )
        assert result == plan
        assert len(runner.invocations) == 1
        assert runner.invocations[0].name == "superpowers:writing-plans"
