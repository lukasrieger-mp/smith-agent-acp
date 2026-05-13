"""Tests for gate_impl — drives impl session through Anderson diff-review loop."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding, ReviewFindings
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.services.smith_impl.impl_gate import gate_impl
from smith_acp.services.smith_impl.impl_session import ImplSessionOutput
from smith_acp.services.smith_impl.worktree_baseliner import FakeWorktreeBaseliner
from smith_acp.shared import FakeLlmClient
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _finding() -> Finding:
    return Finding(
        severity="high",
        confidence=90,
        location="src/foo.py:42",
        issue="null deref",
        suggestion="add None guard",
    )


def _impl_output() -> ImplSessionOutput:
    return ImplSessionOutput(
        summary="done",
        files_edited=["src/foo.py"],
        pr_title="[APP-1] test",
        pr_body="# Summary",
    )


class TestGateImpl:
    @pytest.mark.asyncio
    async def test_one_round_succeeds(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[("APP-1", _impl_output())])
        anderson = FakeAndersonFactory()
        await gate_impl(
            plan_path=tmp_path / "plan.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            worktree=tmp_path,
            confident=False,
            llm=llm,
            anderson_factory=anderson,
            baseliner=FakeWorktreeBaseliner(),
        )
        assert len(llm.session_calls) == 1
        assert any(c.mode == "diff" for c in anderson.calls)

    @pytest.mark.asyncio
    async def test_three_rounds_still_high_raises_stuck(
        self, tmp_path: Path,
    ) -> None:
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _impl_output()),
            ("Anderson's findings", _impl_output()),
            ("Anderson's findings", _impl_output()),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="diff",
            findings=ReviewFindings(mode="review", findings=[_finding()]),
        )
        with pytest.raises(GateStuckError) as exc_info:
            await gate_impl(
                plan_path=tmp_path / "plan.md",
                ticket_key="APP-1",
                target_repo=tmp_path,
                worktree=tmp_path,
                confident=False,
                llm=llm,
                anderson_factory=anderson,
                baseliner=FakeWorktreeBaseliner(),
            )
        assert exc_info.value.gate == "impl"

    @pytest.mark.asyncio
    async def test_confident_mode_passes_flag_to_session(
        self, tmp_path: Path,
    ) -> None:
        llm = FakeLlmClient(agentic_session_script=[("APP-1", _impl_output())])
        anderson = FakeAndersonFactory()
        await gate_impl(
            plan_path=tmp_path / "plan.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            worktree=tmp_path,
            confident=True,
            llm=llm,
            anderson_factory=anderson,
            baseliner=FakeWorktreeBaseliner(),
        )
        system = llm.session_calls[0].system
        assert "skip the `./quality-check.sh` loop" in system

    @pytest.mark.asyncio
    async def test_baseliner_called_once(self, tmp_path: Path) -> None:
        """git_range is computed ONCE before the loop, not per round."""
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _impl_output()),
            ("Anderson's findings", _impl_output()),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review_queue(
            mode="diff",
            findings_list=[
                ReviewFindings(mode="review", findings=[_finding()]),
                ReviewFindings(mode="review", findings=[]),
            ],
        )
        baseliner = FakeWorktreeBaseliner()
        await gate_impl(
            plan_path=tmp_path / "plan.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            worktree=tmp_path,
            confident=False,
            llm=llm,
            anderson_factory=anderson,
            baseliner=baseliner,
        )
        assert len(baseliner.calls) == 1
