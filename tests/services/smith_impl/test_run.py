"""Tests for smith_impl_run — top-level orchestrator."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    Finding,
    ImplementTicketInput,
    ImplementTicketOutcome,
    ReviewFindings,
)
from smith_acp.services.smith_impl.enrich import (
    _BriefDraft,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.jira_claimer import FakeJiraClaimer
from smith_acp.services.smith_impl.pr_opener import FakePrOpener
from smith_acp.services.smith_impl.revise_artifact import FakeReviseArtifact
from smith_acp.services.smith_impl.run import smith_impl_run
from smith_acp.services.smith_impl.worktree_baseliner import FakeWorktreeBaseliner
from smith_acp.shared import FakeLlmClient, FakeSkillRunner
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _input(tmp_path: Path) -> ImplementTicketInput:
    return ImplementTicketInput(
        ticket_key="APP-1234",
        target_repo=tmp_path,
        branch="task/x",
        worktree=tmp_path,
    )


def _high_finding() -> Finding:
    return Finding(
        severity="high", confidence=90,
        location="x.md:1", issue="missing", suggestion="add",
    )


class TestSmithImplRun:
    @pytest.mark.asyncio
    async def test_happy_path_success(self, tmp_path: Path) -> None:
        spec = tmp_path / "spec.md"
        spec.write_text("# spec")
        plan = tmp_path / "plan.md"
        plan.write_text("# plan")

        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(agentic_session_script=[
                ("write the brief", _BriefDraft(body="# brief")),
            ]),
            skill_runner=FakeSkillRunner(script=[
                ("superpowers:brainstorming", spec),
                ("superpowers:writing-plans", plan),
                ("superpowers:subagent-driven-development", plan),
            ]),
            anderson_factory=FakeAndersonFactory(),
            claimer=FakeJiraClaimer(),
            pr_opener=FakePrOpener(),
            reviser=FakeReviseArtifact(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert isinstance(result, ImplementTicketOutcome)
        assert result.result == "success"
        assert result.pr_url is not None
        assert "github.com" in result.pr_url

    @pytest.mark.asyncio
    async def test_claim_failure_returns_error(self, tmp_path: Path) -> None:
        claimer = FakeJiraClaimer()
        claimer.fail_next("transition rejected")
        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[]),
            skill_runner=FakeSkillRunner(script=[]),
            anderson_factory=FakeAndersonFactory(),
            claimer=claimer,
            pr_opener=FakePrOpener(),
            reviser=FakeReviseArtifact(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert result.result == "error"
        assert "transition rejected" in (result.reason or "")

    @pytest.mark.asyncio
    async def test_spec_gate_stuck_returns_stuck(self, tmp_path: Path) -> None:
        spec = tmp_path / "spec.md"
        spec.write_text("# spec")

        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="spec",
            findings=ReviewFindings(mode="review", findings=[_high_finding()]),
        )

        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(agentic_session_script=[
                ("write the brief", _BriefDraft(body="# brief")),
            ]),
            skill_runner=FakeSkillRunner(script=[
                ("superpowers:brainstorming", spec),
            ]),
            anderson_factory=anderson,
            claimer=FakeJiraClaimer(),
            pr_opener=FakePrOpener(),
            reviser=FakeReviseArtifact(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert result.result == "stuck"
        assert "spec" in (result.reason or "")

    @pytest.mark.asyncio
    async def test_pr_open_failure_returns_error(self, tmp_path: Path) -> None:
        spec = tmp_path / "spec.md"
        spec.write_text("# spec")
        plan = tmp_path / "plan.md"
        plan.write_text("# plan")

        opener = FakePrOpener()
        opener.fail_next("no commits to push")

        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(agentic_session_script=[
                ("write the brief", _BriefDraft(body="# brief")),
            ]),
            skill_runner=FakeSkillRunner(script=[
                ("superpowers:brainstorming", spec),
                ("superpowers:writing-plans", plan),
                ("superpowers:subagent-driven-development", plan),
            ]),
            anderson_factory=FakeAndersonFactory(),
            claimer=FakeJiraClaimer(),
            pr_opener=opener,
            reviser=FakeReviseArtifact(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert result.result == "error"
        assert "no commits" in (result.reason or "")
