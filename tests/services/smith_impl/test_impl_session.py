"""Tests for run_impl_session."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding
from smith_acp.services.smith_impl.impl_session import (
    ImplSessionOutput,
    run_impl_session,
)
from smith_acp.shared import FakeLlmClient


def _finding() -> Finding:
    return Finding(
        severity="high",
        confidence=90,
        location="src/foo.py:1",
        issue="null deref",
        suggestion="add None check",
    )


def _output() -> ImplSessionOutput:
    return ImplSessionOutput(
        summary="done",
        files_edited=["src/foo.py"],
        pr_title="[APP-42] test",
        pr_body="# Summary\n\nbody",
    )


class TestRunImplSession:
    @pytest.mark.asyncio
    async def test_default_mode_uses_quality_check_prompt(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[("APP-42", _output())])
        await run_impl_session(
            plan_path=tmp_path / "plan.md",
            ticket_key="APP-42",
            worktree=tmp_path,
            confident=False,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        assert len(llm.session_calls) == 1
        system = llm.session_calls[0].system
        assert "quality-check.sh" in system
        assert "until it passes" in system

    @pytest.mark.asyncio
    async def test_confident_mode_skips_quality_check(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[("APP-42", _output())])
        await run_impl_session(
            plan_path=tmp_path / "plan.md",
            ticket_key="APP-42",
            worktree=tmp_path,
            confident=True,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        system = llm.session_calls[0].system
        assert "skip the `./quality-check.sh` loop" in system

    @pytest.mark.asyncio
    async def test_round_two_includes_prior_findings(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[
            ("Anderson's findings", _output()),
        ])
        await run_impl_session(
            plan_path=tmp_path / "plan.md",
            ticket_key="APP-42",
            worktree=tmp_path,
            confident=False,
            prior_findings=[_finding()],
            round_num=2,
            llm=llm,
        )
        prompt = llm.session_calls[0].user
        assert "Anderson's findings from round 1" in prompt

    @pytest.mark.asyncio
    async def test_returns_typed_session_output(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[("APP-1", _output())])
        result = await run_impl_session(
            plan_path=tmp_path / "p.md",
            ticket_key="APP-1",
            worktree=tmp_path,
            confident=False,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        assert result.pr_title == "[APP-42] test"
        assert result.summary == "done"
