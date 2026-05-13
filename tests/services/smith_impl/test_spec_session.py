"""Tests for run_spec_session."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding
from smith_acp.services.smith_impl.spec_session import (
    _SpecSessionOutput,  # pyright: ignore[reportPrivateUsage]
    run_spec_session,
)
from smith_acp.shared import FakeLlmClient


def _finding() -> Finding:
    return Finding(
        severity="high",
        confidence=90,
        location="docs/spec.md",
        issue="DoD ambiguous",
        suggestion="define done criteria as a bullet list",
    )


class TestRunSpecSession:
    @pytest.mark.asyncio
    async def test_round_one_returns_artifact_path(self, tmp_path: Path) -> None:
        result_path = tmp_path / "docs/spec.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _SpecSessionOutput(artifact_path=str(result_path))),
        ])
        out = await run_spec_session(
            brief_path=tmp_path / "brief.md",
            ticket_key="APP-42",
            target_repo=tmp_path,
            prior_artifact_path=None,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        assert out == result_path
        assert len(llm.session_calls) == 1

    @pytest.mark.asyncio
    async def test_round_two_includes_prior_findings_in_prompt(
        self, tmp_path: Path,
    ) -> None:
        result_path = tmp_path / "docs/spec.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("Anderson's findings", _SpecSessionOutput(artifact_path=str(result_path))),
        ])
        await run_spec_session(
            brief_path=tmp_path / "brief.md",
            ticket_key="APP-42",
            target_repo=tmp_path,
            prior_artifact_path=result_path,
            prior_findings=[_finding()],
            round_num=2,
            llm=llm,
        )
        assert len(llm.session_calls) == 1
        prompt = llm.session_calls[0].user
        assert "Anderson's findings from round 1" in prompt
        assert str(result_path) in prompt

    @pytest.mark.asyncio
    async def test_uses_agentic_session_not_call(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _SpecSessionOutput(artifact_path=str(tmp_path / "s.md"))),
        ])
        await run_spec_session(
            brief_path=tmp_path / "b.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            prior_artifact_path=None,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        assert len(llm.session_calls) == 1
        assert len(llm.calls) == 0
