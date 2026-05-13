"""Tests for run_smith_impl (the orchestration layer)."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import ImplementTicketInput, ImplementTicketOutcome
from smith_acp.services.smith_impl.enrich import (
    _BriefDraft,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.impl_session import ImplSessionOutput
from smith_acp.services.smith_impl.jira_claimer import FakeJiraClaimer
from smith_acp.services.smith_impl.plan_session import (
    _PlanSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.pr_opener import FakePrOpener
from smith_acp.services.smith_impl.spec_session import (
    _SpecSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.worktree_baseliner import FakeWorktreeBaseliner
from smith_acp.shared import FakeLlmClient
from smith_acp.shared.anderson_factory import FakeAndersonFactory
from smith_acp.worker.deps import SmithImplDeps
from smith_acp.worker.handlers.smith_impl import run_smith_impl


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


def _fake_deps(llm: FakeLlmClient) -> SmithImplDeps:
    return SmithImplDeps(
        llm=llm,
        anderson_factory=FakeAndersonFactory(),
        claimer=FakeJiraClaimer(),
        pr_opener=FakePrOpener(),
        baseliner=FakeWorktreeBaseliner(),
    )


class TestRunSmithImpl:
    @pytest.mark.asyncio
    async def test_happy_path_returns_success(self, tmp_path: Path) -> None:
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
                pr_body="# body",
            )),
        ])
        result = await run_smith_impl(input=_input(tmp_path), deps=_fake_deps(llm))
        assert isinstance(result, ImplementTicketOutcome)
        assert result.result == "success"
