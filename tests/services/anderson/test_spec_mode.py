"""Tests for review_spec — Anderson spec-mode handler."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding, ReviewFindings, SpecReviewInput
from smith_acp.services.anderson.spec_mode import review_spec
from smith_acp.shared import FakeLlmClient


def _spec_input(tmp_path: Path) -> SpecReviewInput:
    spec = tmp_path / "spec.md"
    spec.write_text("# spec content")
    return SpecReviewInput(
        mode="spec",
        artifact_path=spec,
        target_repo=tmp_path,
        round=1,
    )


class TestReviewSpec:
    @pytest.mark.asyncio
    async def test_returns_canned_findings(self, tmp_path: Path) -> None:
        canned = ReviewFindings(
            mode="review",
            findings=[
                Finding(
                    severity="high", confidence=90,
                    location="L1", issue="bug", suggestion="fix",
                ),
            ],
        )
        llm = FakeLlmClient(agentic_session_script=[("Review the spec at", canned)])
        result = await review_spec(_spec_input(tmp_path), llm)
        assert isinstance(result, ReviewFindings)
        assert len(result.findings) == 1
        assert result.findings[0].confidence == 90

    @pytest.mark.asyncio
    async def test_empty_findings_passes_through(self, tmp_path: Path) -> None:
        canned = ReviewFindings(mode="review", findings=[])
        llm = FakeLlmClient(agentic_session_script=[("Review the spec at", canned)])
        result = await review_spec(_spec_input(tmp_path), llm)
        assert result.findings == []

    @pytest.mark.asyncio
    async def test_uses_run_agentic_session_not_call(self, tmp_path: Path) -> None:
        """Verify spec_mode uses run_agentic_session, not call."""
        canned = ReviewFindings(mode="review", findings=[])
        llm = FakeLlmClient(agentic_session_script=[("Review the spec", canned)])
        await review_spec(_spec_input(tmp_path), llm)
        assert len(llm.session_calls) == 1
        assert len(llm.calls) == 0
