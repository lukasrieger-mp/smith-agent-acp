"""Tests for smith_fixer_run — top-level fixer orchestrator."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    FixerOutcome,
    FixPrRoundInput,
    TriageDecision,
)
from smith_acp.services.smith_fixer.anderson_factory import FakeAndersonFactory
from smith_acp.services.smith_fixer.fix_applier import FakeFixApplier, FixOutcome
from smith_acp.services.smith_fixer.git_pusher import FakeGitPusher
from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.services.smith_fixer.run import smith_fixer_run
from smith_acp.services.smith_fixer.triage_classifier import (
    _RawClassification,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.shared import FakeLlmClient


def _input(tmp_path: Path) -> FixPrRoundInput:
    return FixPrRoundInput(
        pr_number=891,
        branch="task/x",
        target_repo=tmp_path,
        worktree=tmp_path,
    )


def _thread(thread_id: str = "PRRT_x") -> ReviewThread:
    return ReviewThread(
        thread_id=thread_id,
        path="src/foo.kt",
        line=42,
        body="finding text",
        author="alice",
    )


class TestSmithFixerRun:
    @pytest.mark.asyncio
    async def test_no_threads_returns_degenerate(self, tmp_path: Path) -> None:
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[]),
            threads=[],
            anderson_factory=FakeAndersonFactory(),
            fix_applier=FakeFixApplier(),
            pusher=FakeGitPusher(),
        )
        assert isinstance(result, FixerOutcome)
        assert result.result == "degenerate"
        assert result.fix_count == 0
        assert result.dismiss_count == 0

    @pytest.mark.asyncio
    async def test_one_fix_returns_continuing(self, tmp_path: Path) -> None:
        thread = _thread("PRRT_fix")
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("classify", _RawClassification(action="fix", reasoning="real")),
            ]),
            threads=[thread],
            anderson_factory=FakeAndersonFactory(),
            fix_applier=FakeFixApplier(),
            pusher=FakeGitPusher(),
        )
        assert result.result == "continuing"
        assert result.fix_count == 1
        assert result.dismiss_count == 0

    @pytest.mark.asyncio
    async def test_one_dismissal_drop_returns_converged(self, tmp_path: Path) -> None:
        thread = _thread("PRRT_dismiss")
        anderson = FakeAndersonFactory()
        anderson.register_decision(
            thread_id="PRRT_dismiss",
            decision=TriageDecision(mode="triage", decision="drop", reason="ok"),
        )
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("classify", _RawClassification(
                    action="dismiss-not-applicable", reasoning="x",
                )),
            ]),
            threads=[thread],
            anderson_factory=anderson,
            fix_applier=FakeFixApplier(),
            pusher=FakeGitPusher(),
        )
        assert result.result == "converged"
        assert result.dismiss_count == 1
        assert result.fix_count == 0

    @pytest.mark.asyncio
    async def test_anderson_hold_converts_to_fix(self, tmp_path: Path) -> None:
        """If Anderson holds a dismissal, the thread is treated as a fix."""
        thread = _thread("PRRT_dismiss")
        anderson = FakeAndersonFactory()
        anderson.register_decision(
            thread_id="PRRT_dismiss",
            decision=TriageDecision(
                mode="triage", decision="hold", reason="Smith's reasoning wrong",
            ),
        )
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("classify", _RawClassification(
                    action="dismiss-not-applicable", reasoning="x",
                )),
            ]),
            threads=[thread],
            anderson_factory=anderson,
            fix_applier=FakeFixApplier(),
            pusher=FakeGitPusher(),
        )
        assert result.result == "continuing"
        assert result.fix_count == 1
        assert result.dismiss_count == 0

    @pytest.mark.asyncio
    async def test_anderson_escalate_records_escalation(self, tmp_path: Path) -> None:
        thread = _thread("PRRT_esc")
        anderson = FakeAndersonFactory()
        anderson.register_decision(
            thread_id="PRRT_esc",
            decision=TriageDecision(
                mode="triage", decision="escalate", reason="needs human",
            ),
        )
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("classify", _RawClassification(
                    action="dismiss-not-applicable", reasoning="x",
                )),
            ]),
            threads=[thread],
            anderson_factory=anderson,
            fix_applier=FakeFixApplier(),
            pusher=FakeGitPusher(),
        )
        assert len(result.escalations) == 1
        assert result.escalations[0].thread_id == "PRRT_esc"
        assert result.dismiss_count == 1

    @pytest.mark.asyncio
    async def test_fix_with_failed_push_returns_stuck(self, tmp_path: Path) -> None:
        thread = _thread("PRRT_fix")
        pusher = FakeGitPusher()
        pusher.fail_next("network blip")
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("classify", _RawClassification(action="fix", reasoning="real")),
            ]),
            threads=[thread],
            anderson_factory=FakeAndersonFactory(),
            fix_applier=FakeFixApplier(),
            pusher=pusher,
        )
        assert result.result == "stuck"
        assert result.fix_count == 1
        assert "network blip" in (result.reason or "")

    @pytest.mark.asyncio
    async def test_fix_apply_failure_returns_stuck(self, tmp_path: Path) -> None:
        """If a fix can't be applied (quality check failed), the round is stuck."""
        thread = _thread("PRRT_fix")
        applier = FakeFixApplier()
        applier.register_outcome(
            thread_id="PRRT_fix",
            outcome=FixOutcome(
                success=False,
                quality_check_passed=False,
                error_message="quality check failed",
            ),
        )
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("classify", _RawClassification(action="fix", reasoning="real")),
            ]),
            threads=[thread],
            anderson_factory=FakeAndersonFactory(),
            fix_applier=applier,
            pusher=FakeGitPusher(),
        )
        assert result.result == "stuck"
        assert "quality check" in (result.reason or "").lower()
