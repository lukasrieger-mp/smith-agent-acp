"""Tests for gate_with_anderson_loop."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from smith_acp.protocol import (
    AndersonInput,
    Finding,
    ReviewFindings,
    SpecReviewInput,
)
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.services.smith_impl.revise_artifact import FakeReviseArtifact
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _high_finding() -> Finding:
    return Finding(
        severity="high", confidence=90,
        location="x.md:1", issue="missing", suggestion="add",
    )


def _low_finding() -> Finding:
    return Finding(
        severity="low", confidence=90,
        location="x.md:1", issue="nit", suggestion="x",
    )


def _spec_builder(artifact: Path) -> Callable[[int], AndersonInput]:
    def make(round_num: int) -> AndersonInput:
        return SpecReviewInput(
            mode="spec", artifact_path=artifact,
            target_repo=Path("/r"), round=round_num,
        )
    return make


class TestGateWithAndersonLoop:
    @pytest.mark.asyncio
    async def test_converges_round_1_no_findings(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        artifact.write_text("# spec")
        anderson = FakeAndersonFactory()
        reviser = FakeReviseArtifact()

        result = await gate_with_anderson_loop(
            gate_name="spec",
            artifact_path=artifact,
            build_input=_spec_builder(artifact),
            anderson_factory=anderson,
            reviser=reviser,
        )
        assert result == artifact
        assert reviser.revisions == []

    @pytest.mark.asyncio
    async def test_converges_round_1_only_low_findings(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        artifact.write_text("# spec")
        anderson = FakeAndersonFactory()
        anderson.register_review(mode="spec", findings=ReviewFindings(
            mode="review", findings=[_low_finding()],
        ))
        reviser = FakeReviseArtifact()
        result = await gate_with_anderson_loop(
            gate_name="spec",
            artifact_path=artifact,
            build_input=_spec_builder(artifact),
            anderson_factory=anderson,
            reviser=reviser,
        )
        assert result == artifact
        assert reviser.revisions == []

    @pytest.mark.asyncio
    async def test_converges_round_2_after_one_revision(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        artifact.write_text("# spec")
        anderson = FakeAndersonFactory()
        anderson.register_review_queue(mode="spec", findings_list=[
            ReviewFindings(mode="review", findings=[_high_finding()]),
            ReviewFindings(mode="review", findings=[]),
        ])
        reviser = FakeReviseArtifact()
        result = await gate_with_anderson_loop(
            gate_name="spec",
            artifact_path=artifact,
            build_input=_spec_builder(artifact),
            anderson_factory=anderson,
            reviser=reviser,
        )
        assert result == artifact
        assert reviser.revisions == [(artifact, 1)]

    @pytest.mark.asyncio
    async def test_stuck_after_3_rounds_high_sev(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        artifact.write_text("# spec")
        anderson = FakeAndersonFactory()
        anderson.register_review(mode="spec", findings=ReviewFindings(
            mode="review", findings=[_high_finding()],
        ))
        reviser = FakeReviseArtifact()
        with pytest.raises(GateStuckError) as exc:
            await gate_with_anderson_loop(
                gate_name="spec",
                artifact_path=artifact,
                build_input=_spec_builder(artifact),
                anderson_factory=anderson,
                reviser=reviser,
            )
        assert exc.value.gate == "spec"
        assert exc.value.rounds == 3
        # 2 revisions (after rounds 1 and 2), then 3rd round still stuck
        assert len(reviser.revisions) == 2
