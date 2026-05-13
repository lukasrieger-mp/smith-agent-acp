"""Tests for run_anderson."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import ReviewFindings, SpecReviewInput
from smith_acp.shared import FakeLlmClient
from smith_acp.worker.deps import AndersonDeps
from smith_acp.worker.handlers.anderson import run_anderson


class TestRunAnderson:
    @pytest.mark.asyncio
    async def test_spec_input_returns_review_findings(
        self, tmp_path: Path,
    ) -> None:
        canned = ReviewFindings(mode="review", findings=[])
        llm = FakeLlmClient(agentic_session_script=[
            ("Review the spec", canned),
        ])
        deps = AndersonDeps(llm=llm)
        result = await run_anderson(
            input=SpecReviewInput(
                mode="spec",
                artifact_path=tmp_path / "spec.md",
                target_repo=tmp_path,
                round=1,
            ),
            deps=deps,
        )
        assert isinstance(result, ReviewFindings)
        assert len(llm.session_calls) == 1
