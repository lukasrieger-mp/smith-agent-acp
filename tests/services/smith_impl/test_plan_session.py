"""Tests for run_plan_session."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding
from smith_acp.services.smith_impl.plan_session import (
    _PlanSessionOutput,  # pyright: ignore[reportPrivateUsage]
    run_plan_session,
)
from smith_acp.shared import FakeLlmClient


def _finding() -> Finding:
    return Finding(
        severity="high",
        confidence=90,
        location="docs/plan.md",
        issue="task 3 missing test step",
        suggestion="add a failing-test step before the implementation step",
    )


class TestRunPlanSession:
    @pytest.mark.asyncio
    async def test_round_one_returns_artifact_path(self, tmp_path: Path) -> None:
        result_path = tmp_path / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _PlanSessionOutput(artifact_path=str(result_path))),
        ])
        out = await run_plan_session(
            spec_path=tmp_path / "spec.md",
            ticket_key="APP-42",
            target_repo=tmp_path,
            prior_artifact_path=None,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        assert out == result_path

    @pytest.mark.asyncio
    async def test_round_two_includes_prior_findings(self, tmp_path: Path) -> None:
        result_path = tmp_path / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("Anderson's findings", _PlanSessionOutput(artifact_path=str(result_path))),
        ])
        await run_plan_session(
            spec_path=tmp_path / "spec.md",
            ticket_key="APP-42",
            target_repo=tmp_path,
            prior_artifact_path=result_path,
            prior_findings=[_finding()],
            round_num=2,
            llm=llm,
        )
        prompt = llm.session_calls[0].user
        assert "Anderson's findings from round 1" in prompt
        assert str(result_path) in prompt

    @pytest.mark.asyncio
    async def test_uses_agentic_session_not_call(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _PlanSessionOutput(artifact_path=str(tmp_path / "p.md"))),
        ])
        await run_plan_session(
            spec_path=tmp_path / "s.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            prior_artifact_path=None,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        assert len(llm.calls) == 0
