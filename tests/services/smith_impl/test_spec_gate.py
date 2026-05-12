"""Tests for gate_spec."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.revise_artifact import FakeReviseArtifact
from smith_acp.services.smith_impl.spec_gate import gate_spec
from smith_acp.shared import FakeSkillRunner
from smith_acp.shared.anderson_factory import FakeAndersonFactory


class TestGateSpec:
    @pytest.mark.asyncio
    async def test_invokes_brainstorming_and_returns_converged_path(
        self, tmp_path: Path,
    ) -> None:
        brief = tmp_path / "brief.md"
        brief.write_text("brief contents")
        spec = tmp_path / "spec.md"
        spec.write_text("# spec")

        runner = FakeSkillRunner(script=[("superpowers:brainstorming", spec)])
        anderson = FakeAndersonFactory()  # default empty findings → converged round 1

        result = await gate_spec(
            brief_path=brief,
            target_repo=tmp_path,
            skill_runner=runner,
            anderson_factory=anderson,
            reviser=FakeReviseArtifact(),
        )
        assert result == spec
        assert len(runner.invocations) == 1
        assert runner.invocations[0].name == "superpowers:brainstorming"
