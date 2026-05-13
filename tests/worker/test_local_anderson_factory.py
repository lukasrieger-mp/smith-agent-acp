"""Tests for LocalAndersonFactory."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import ReviewFindings, SpecReviewInput
from smith_acp.shared import FakeLlmClient
from smith_acp.worker.local_anderson_factory import LocalAndersonFactory


class TestLocalAndersonFactory:
    @pytest.mark.asyncio
    async def test_delegates_spec_input_to_anderson_run(
        self, tmp_path: Path,
    ) -> None:
        canned = ReviewFindings(mode="review", findings=[])
        llm = FakeLlmClient(agentic_session_script=[
            ("Review the spec", canned),
        ])
        factory = LocalAndersonFactory(llm=llm)
        result = await factory.invoke(SpecReviewInput(
            mode="spec",
            artifact_path=tmp_path / "spec.md",
            target_repo=tmp_path,
            round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert len(llm.session_calls) == 1
