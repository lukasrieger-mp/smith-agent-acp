"""Tests for smith_fixer_run — holistic fixer orchestrator."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    FixerOutcome,
    FixerReviewOutput,
    FixPrRoundInput,
    PrReviewReport,
    ThreadOutcome,
    ThreadValidation,
)
from smith_acp.services.smith_fixer.git_pusher import FakeGitPusher
from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.services.smith_fixer.run import smith_fixer_run
from smith_acp.shared import FakeLlmClient
from smith_acp.shared.anderson_factory import FakeAndersonFactory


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


def _report(*outcomes: ThreadOutcome) -> PrReviewReport:
    return PrReviewReport(
        thread_outcomes=list(outcomes),
        files_edited=["src/foo.kt"] if outcomes else [],
        summary="smith session summary",
    )


class TestSmithFixerRun:
    @pytest.mark.asyncio
    async def test_no_threads_returns_degenerate(self, tmp_path: Path) -> None:
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(),
            threads=[],
            anderson_factory=FakeAndersonFactory(),
            pusher=FakeGitPusher(),
        )
        assert isinstance(result, FixerOutcome)
        assert result.result == "degenerate"
        assert result.fix_count == 0
        assert result.dismiss_count == 0

    @pytest.mark.asyncio
    async def test_smith_fixes_anderson_agrees_returns_continuing(
        self, tmp_path: Path,
    ) -> None:
        thread = _thread("PRRT_fix")
        smith_report = _report(ThreadOutcome(
            thread_id="PRRT_fix", action="fix", reasoning="real issue",
        ))
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(agentic_session_script=[
                ("Unresolved review threads", smith_report),
            ]),
            threads=[thread],
            anderson_factory=FakeAndersonFactory(),
            pusher=FakeGitPusher(),
        )
        assert result.result == "continuing"
        assert result.fix_count == 1
        assert result.dismiss_count == 0

    @pytest.mark.asyncio
    async def test_smith_dismisses_anderson_agrees_returns_converged(
        self, tmp_path: Path,
    ) -> None:
        thread = _thread("PRRT_dismiss")
        smith_report = _report(ThreadOutcome(
            thread_id="PRRT_dismiss",
            action="dismiss-not-applicable",
            reasoning="comment misreads code",
        ))
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(agentic_session_script=[
                ("Unresolved review threads", smith_report),
            ]),
            threads=[thread],
            anderson_factory=FakeAndersonFactory(),
            pusher=FakeGitPusher(),
        )
        assert result.result == "converged"
        assert result.fix_count == 0
        assert result.dismiss_count == 1

    @pytest.mark.asyncio
    async def test_anderson_overrules_dismissal_triggers_overrule_session(
        self, tmp_path: Path,
    ) -> None:
        """Smith dismisses; Anderson says disagree-must-fix → second Smith session."""
        thread = _thread("PRRT_overruled")
        primary_report = _report(ThreadOutcome(
            thread_id="PRRT_overruled",
            action="dismiss-not-applicable",
            reasoning="misreads code",
        ))
        overrule_report = _report(ThreadOutcome(
            thread_id="PRRT_overruled",
            action="fix",
            reasoning="anderson was right; fixed",
        ))
        anderson = FakeAndersonFactory()
        anderson.register_fixer_review(
            pr_number=891,
            output=FixerReviewOutput(
                mode="fixer-review",
                thread_validations=[ThreadValidation(
                    thread_id="PRRT_overruled",
                    decision="disagree-must-fix",
                    reason="the file IS in scope",
                )],
            ),
        )
        llm = FakeLlmClient(agentic_session_script=[
            ("Unresolved review threads", primary_report),
            ("Anderson overruled the following dismissals", overrule_report),
        ])
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=llm,
            threads=[thread],
            anderson_factory=anderson,
            pusher=FakeGitPusher(),
        )
        assert result.result == "continuing"
        assert result.fix_count == 1
        assert result.dismiss_count == 0
        assert len(llm.session_calls) == 2

    @pytest.mark.asyncio
    async def test_anderson_escalates_records_escalation(
        self, tmp_path: Path,
    ) -> None:
        thread = _thread("PRRT_esc")
        smith_report = _report(ThreadOutcome(
            thread_id="PRRT_esc",
            action="dismiss-not-worth-it",
            reasoning="not worth the regression",
        ))
        anderson = FakeAndersonFactory()
        anderson.register_fixer_review(
            pr_number=891,
            output=FixerReviewOutput(
                mode="fixer-review",
                thread_validations=[ThreadValidation(
                    thread_id="PRRT_esc",
                    decision="escalate",
                    reason="needs human judgment",
                )],
            ),
        )
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(agentic_session_script=[
                ("Unresolved review threads", smith_report),
            ]),
            threads=[thread],
            anderson_factory=anderson,
            pusher=FakeGitPusher(),
        )
        assert result.dismiss_count == 1
        assert len(result.escalations) == 1
        assert result.escalations[0].thread_id == "PRRT_esc"
        assert result.escalations[0].reason == "needs human judgment"

    @pytest.mark.asyncio
    async def test_anderson_disagree_unknown_thread_id_escalates(
        self, tmp_path: Path,
    ) -> None:
        """If Anderson overrules a thread_id Smith never reported on, escalate."""
        thread = _thread("PRRT_real")
        smith_report = _report(ThreadOutcome(
            thread_id="PRRT_real",
            action="dismiss-not-applicable",
            reasoning="misreads",
        ))
        anderson = FakeAndersonFactory()
        anderson.register_fixer_review(
            pr_number=891,
            output=FixerReviewOutput(
                mode="fixer-review",
                thread_validations=[ThreadValidation(
                    thread_id="PRRT_hallucinated",
                    decision="disagree-must-fix",
                    reason="anderson invented this id",
                )],
            ),
        )
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(agentic_session_script=[
                ("Unresolved review threads", smith_report),
            ]),
            threads=[thread],
            anderson_factory=anderson,
            pusher=FakeGitPusher(),
        )
        assert result.dismiss_count == 1
        assert len(result.escalations) == 1
        assert result.escalations[0].thread_id == "PRRT_hallucinated"

    @pytest.mark.asyncio
    async def test_fix_with_failed_push_returns_stuck(
        self, tmp_path: Path,
    ) -> None:
        thread = _thread("PRRT_fix")
        smith_report = _report(ThreadOutcome(
            thread_id="PRRT_fix", action="fix", reasoning="real",
        ))
        pusher = FakeGitPusher()
        pusher.fail_next("network blip")
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(agentic_session_script=[
                ("Unresolved review threads", smith_report),
            ]),
            threads=[thread],
            anderson_factory=FakeAndersonFactory(),
            pusher=pusher,
        )
        assert result.result == "stuck"
        assert result.fix_count == 1
        assert "network blip" in (result.reason or "")

    @pytest.mark.asyncio
    async def test_dismiss_only_skips_push(self, tmp_path: Path) -> None:
        """If no fixes happened, no push is attempted."""
        thread = _thread("PRRT_dismiss")
        smith_report = _report(ThreadOutcome(
            thread_id="PRRT_dismiss",
            action="dismiss-not-applicable",
            reasoning="misreads",
        ))
        pusher = FakeGitPusher()
        await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(agentic_session_script=[
                ("Unresolved review threads", smith_report),
            ]),
            threads=[thread],
            anderson_factory=FakeAndersonFactory(),
            pusher=pusher,
        )
        assert pusher.calls == []

    @pytest.mark.asyncio
    async def test_smith_session_receives_holistic_prompt(
        self, tmp_path: Path,
    ) -> None:
        """Smith's user prompt lists all threads with their bodies/ids."""
        threads = [_thread("PRRT_a"), _thread("PRRT_b")]
        smith_report = _report(
            ThreadOutcome(thread_id="PRRT_a", action="fix", reasoning="x"),
            ThreadOutcome(thread_id="PRRT_b", action="fix", reasoning="y"),
        )
        llm = FakeLlmClient(agentic_session_script=[
            ("PRRT_a", smith_report),
        ])
        await smith_fixer_run(
            input=_input(tmp_path),
            llm=llm,
            threads=threads,
            anderson_factory=FakeAndersonFactory(),
            pusher=FakeGitPusher(),
        )
        assert len(llm.session_calls) == 1
        prompt = llm.session_calls[0].user
        assert "PRRT_a" in prompt
        assert "PRRT_b" in prompt
        assert "finding text" in prompt
