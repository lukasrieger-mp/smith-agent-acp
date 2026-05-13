"""Integration tests for smith_impl_run — full ticket lifecycle."""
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
from smith_acp.services.smith_impl.impl_session import ImplSessionOutput
from smith_acp.services.smith_impl.jira_claimer import FakeJiraClaimer
from smith_acp.services.smith_impl.plan_session import (
    _PlanSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.pr_opener import FakePrOpener
from smith_acp.services.smith_impl.run import smith_impl_run
from smith_acp.services.smith_impl.spec_session import (
    _SpecSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.worktree_baseliner import FakeWorktreeBaseliner
from smith_acp.shared import FakeLlmClient
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _input(tmp_path: Path) -> ImplementTicketInput:
    target = tmp_path / "repo"
    target.mkdir()
    wt = tmp_path / "wt"
    wt.mkdir()
    return ImplementTicketInput(
        ticket_key="APP-42",
        target_repo=target,
        branch="task/APP-42",
        worktree=wt,
    )


def _high_finding() -> Finding:
    return Finding(
        severity="high",
        confidence=90,
        location="docs/spec.md",
        issue="unresolved",
        suggestion="define",
    )


class TestSmithImplRun:
    @pytest.mark.asyncio
    async def test_happy_path_success(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "repo" / "docs/spec.md"
        plan_path = tmp_path / "repo" / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _BriefDraft(body="brief")),
            ("APP-42", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("APP-42", _PlanSessionOutput(artifact_path=str(plan_path))),
            ("APP-42", ImplSessionOutput(
                summary="done",
                files_edited=["src/foo.py"],
                pr_title="[APP-42] done",
                pr_body="# Summary\n\nbody",
            )),
        ])
        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=llm,
            anderson_factory=FakeAndersonFactory(),
            claimer=FakeJiraClaimer(),
            pr_opener=FakePrOpener(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert isinstance(result, ImplementTicketOutcome)
        assert result.result == "success"
        assert result.pr_url is not None

    @pytest.mark.asyncio
    async def test_claim_failure_returns_error(self, tmp_path: Path) -> None:
        claimer = FakeJiraClaimer()
        claimer.fail_next("transition rejected")
        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(),
            anderson_factory=FakeAndersonFactory(),
            claimer=claimer,
            pr_opener=FakePrOpener(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert result.result == "error"
        assert "transition rejected" in (result.reason or "")

    @pytest.mark.asyncio
    async def test_spec_gate_stuck_returns_stuck(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "repo" / "docs/spec.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _BriefDraft(body="brief")),
            ("APP-42", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("Anderson's findings", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("Anderson's findings", _SpecSessionOutput(artifact_path=str(spec_path))),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="spec",
            findings=ReviewFindings(mode="review", findings=[_high_finding()]),
        )
        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=llm,
            anderson_factory=anderson,
            claimer=FakeJiraClaimer(),
            pr_opener=FakePrOpener(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert result.result == "stuck"
        assert "spec" in (result.reason or "").lower()

    @pytest.mark.asyncio
    async def test_pr_open_failure_returns_error(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "repo" / "docs/spec.md"
        plan_path = tmp_path / "repo" / "docs/plan.md"
        opener = FakePrOpener()
        opener.fail_next("no commits to push")
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _BriefDraft(body="brief")),
            ("APP-42", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("APP-42", _PlanSessionOutput(artifact_path=str(plan_path))),
            ("APP-42", ImplSessionOutput(
                summary="done",
                files_edited=["src/foo.py"],
                pr_title="[APP-42] done",
                pr_body="# Summary\n\nbody",
            )),
        ])
        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=llm,
            anderson_factory=FakeAndersonFactory(),
            claimer=FakeJiraClaimer(),
            pr_opener=opener,
            baseliner=FakeWorktreeBaseliner(),
        )
        assert result.result == "error"
        assert "no commits" in (result.reason or "")

    @pytest.mark.asyncio
    async def test_pr_title_and_body_flow_from_impl_session_into_pr_opener(
        self, tmp_path: Path,
    ) -> None:
        spec_path = tmp_path / "repo" / "docs/spec.md"
        plan_path = tmp_path / "repo" / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _BriefDraft(body="brief")),
            ("APP-42", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("APP-42", _PlanSessionOutput(artifact_path=str(plan_path))),
            ("APP-42", ImplSessionOutput(
                summary="done",
                files_edited=["src/foo.py"],
                pr_title="[APP-42] dark mode toggle",
                pr_body="## What changed\n- toggle\n## How it was tested\n- ./qc.sh",
            )),
        ])
        opener = FakePrOpener()
        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=llm,
            anderson_factory=FakeAndersonFactory(),
            claimer=FakeJiraClaimer(),
            pr_opener=opener,
            baseliner=FakeWorktreeBaseliner(),
        )
        assert result.result == "success"
        assert len(opener.calls) == 1
        assert opener.calls[0].title == "[APP-42] dark mode toggle"
        assert "## What changed" in opener.calls[0].body
