"""Tests for gate_spec — drives spec session through Anderson loop."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding, ReviewFindings
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.services.smith_impl.spec_gate import gate_spec
from smith_acp.services.smith_impl.spec_session import (
    _SpecSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.shared import FakeLlmClient
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _finding() -> Finding:
    return Finding(
        severity="high",
        confidence=90,
        location="docs/spec.md",
        issue="DoD ambiguous",
        suggestion="define done criteria as bullets",
    )


class TestGateSpec:
    @pytest.mark.asyncio
    async def test_one_round_returns_spec_path(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "docs/spec.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _SpecSessionOutput(artifact_path=str(spec_path))),
        ])
        anderson = FakeAndersonFactory()
        result = await gate_spec(
            brief_path=tmp_path / "brief.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            llm=llm,
            anderson_factory=anderson,
        )
        assert result == spec_path

    @pytest.mark.asyncio
    async def test_two_rounds_high_then_empty_returns_after_revision(
        self, tmp_path: Path,
    ) -> None:
        spec_path = tmp_path / "docs/spec.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("Anderson's findings", _SpecSessionOutput(artifact_path=str(spec_path))),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review_queue(
            mode="spec",
            findings_list=[
                ReviewFindings(mode="review", findings=[_finding()]),
                ReviewFindings(mode="review", findings=[]),
            ],
        )
        result = await gate_spec(
            brief_path=tmp_path / "brief.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            llm=llm,
            anderson_factory=anderson,
        )
        assert result == spec_path
        assert len(llm.session_calls) == 2

    @pytest.mark.asyncio
    async def test_three_rounds_still_high_raises_stuck(
        self, tmp_path: Path,
    ) -> None:
        spec_path = tmp_path / "docs/spec.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("Anderson's findings", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("Anderson's findings", _SpecSessionOutput(artifact_path=str(spec_path))),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="spec",
            findings=ReviewFindings(mode="review", findings=[_finding()]),
        )
        with pytest.raises(GateStuckError) as exc_info:
            await gate_spec(
                brief_path=tmp_path / "brief.md",
                ticket_key="APP-1",
                target_repo=tmp_path,
                llm=llm,
                anderson_factory=anderson,
            )
        assert exc_info.value.gate == "spec"
