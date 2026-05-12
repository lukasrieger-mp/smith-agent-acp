"""Tests for gate_impl."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.impl_gate import gate_impl
from smith_acp.services.smith_impl.revise_artifact import FakeReviseArtifact
from smith_acp.services.smith_impl.worktree_baseliner import FakeWorktreeBaseliner
from smith_acp.shared import FakeSkillRunner
from smith_acp.shared.anderson_factory import FakeAndersonFactory


class TestGateImpl:
    @pytest.mark.asyncio
    async def test_invokes_subagent_skill_and_runs_diff_review(
        self, tmp_path: Path,
    ) -> None:
        plan = tmp_path / "plan.md"
        plan.write_text("# plan")

        runner = FakeSkillRunner(script=[
            ("superpowers:subagent-driven-development", plan),
        ])
        anderson = FakeAndersonFactory()  # default empty → converged round 1

        await gate_impl(
            plan_path=plan,
            target_repo=tmp_path,
            worktree=tmp_path,
            confident=False,
            skill_runner=runner,
            anderson_factory=anderson,
            reviser=FakeReviseArtifact(),
            baseliner=FakeWorktreeBaseliner(),
        )

        assert len(runner.invocations) == 1
        assert runner.invocations[0].name == "superpowers:subagent-driven-development"
        # And anderson was called at least once for the diff review
        assert any(c.mode == "diff" for c in anderson.calls)
