"""Tests for review_spec — Anderson spec-mode handler."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding, ReviewFindings, SpecReviewInput
from smith_acp.services.anderson.spec_mode import (
    _RawFinding,  # pyright: ignore[reportPrivateUsage]
    _RawReview,  # pyright: ignore[reportPrivateUsage]
    review_spec,
)
from smith_acp.shared import FakeLlmClient


def _spec_input(tmp_path: Path) -> tuple[Path, SpecReviewInput]:
    spec = tmp_path / "spec.md"
    spec.write_text("# spec content")
    return spec, SpecReviewInput(
        mode="spec",
        artifact_path=spec,
        target_repo=tmp_path,
        round=1,
    )


class TestReviewSpec:
    @pytest.mark.asyncio
    async def test_returns_filtered_findings(self, tmp_path: Path) -> None:
        _, msg = _spec_input(tmp_path)
        canned = _RawReview(findings=[
            _RawFinding(
                severity="high", confidence=90, location="L1", issue="bug", suggestion="fix",
            ),
            _RawFinding(
                severity="medium", confidence=85, location="L2", issue="x", suggestion="y",
            ),
            # filtered (conf < 80)
            _RawFinding(
                severity="low", confidence=70, location="L3", issue="x", suggestion="y",
            ),
        ])
        llm = FakeLlmClient(call_script=[("Review the following spec document", canned)])
        result = await review_spec(msg, llm)
        assert isinstance(result, ReviewFindings)
        assert len(result.findings) == 2
        assert all(isinstance(f, Finding) for f in result.findings)
        assert all(80 <= f.confidence <= 100 for f in result.findings)

    @pytest.mark.asyncio
    async def test_passes_artifact_content_to_llm(self, tmp_path: Path) -> None:
        spec = tmp_path / "spec.md"
        spec.write_text("# the spec body\nWith specific marker XYZ-LOOKUP")
        msg = SpecReviewInput(
            mode="spec",
            artifact_path=spec,
            target_repo=tmp_path,
            round=1,
        )
        llm = FakeLlmClient(call_script=[
            ("XYZ-LOOKUP", _RawReview(findings=[])),
        ])
        result = await review_spec(msg, llm)
        assert result.findings == []
        assert len(llm.calls) == 1

    @pytest.mark.asyncio
    async def test_empty_findings_passes_through(self, tmp_path: Path) -> None:
        _, msg = _spec_input(tmp_path)
        llm = FakeLlmClient(call_script=[("Review the following spec", _RawReview(findings=[]))])
        result = await review_spec(msg, llm)
        assert result.mode == "review"
        assert result.findings == []

    @pytest.mark.asyncio
    async def test_invalid_severity_dropped(self, tmp_path: Path) -> None:
        _, msg = _spec_input(tmp_path)
        canned = _RawReview(findings=[
            # invalid severity
            _RawFinding(
                severity="critical", confidence=90, location="L1", issue="x", suggestion="y",
            ),
            _RawFinding(
                severity="high", confidence=85, location="L2", issue="x", suggestion="y",
            ),
        ])
        llm = FakeLlmClient(call_script=[("Review", canned)])
        result = await review_spec(msg, llm)
        assert len(result.findings) == 1
        assert result.findings[0].severity == "high"
