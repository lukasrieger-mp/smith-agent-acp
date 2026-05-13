"""Tests for fixer_review_run."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    FixerReviewInput,
    FixerReviewOutput,
    PrReviewReport,
    ThreadOutcome,
    ThreadValidation,
)
from smith_acp.services.anderson.fixer_review_mode import fixer_review_run
from smith_acp.shared import FakeLlmClient


def _smith_report() -> PrReviewReport:
    return PrReviewReport(
        thread_outcomes=[
            ThreadOutcome(thread_id="t1", action="fix", reasoning="real null deref"),
            ThreadOutcome(
                thread_id="t2",
                action="dismiss-not-applicable",
                reasoning="suggestion targets file we did not touch",
            ),
        ],
        files_edited=["src/foo.py"],
        summary="fixed t1, dismissed t2",
    )


def _input(tmp_path: Path) -> FixerReviewInput:
    return FixerReviewInput(
        mode="fixer-review",
        pr_number=891,
        smith_report=_smith_report(),
        target_repo=tmp_path,
        worktree=tmp_path,
    )


class TestFixerReviewRun:
    @pytest.mark.asyncio
    async def test_returns_canned_output(self, tmp_path: Path) -> None:
        canned = FixerReviewOutput(
            mode="fixer-review",
            thread_validations=[
                ThreadValidation(
                    thread_id="t1", decision="agree-fix",
                    reason="edit is sound",
                ),
                ThreadValidation(
                    thread_id="t2", decision="disagree-must-fix",
                    reason="actually the file IS touched in this PR",
                ),
            ],
            overall_concerns=["scope drift in commit 2"],
        )
        llm = FakeLlmClient(agentic_session_script=[
            ("Smith's report on the review feedback", canned),
        ])
        result = await fixer_review_run(_input(tmp_path), llm)
        assert isinstance(result, FixerReviewOutput)
        assert len(result.thread_validations) == 2
        assert result.thread_validations[0].decision == "agree-fix"
        assert result.thread_validations[1].decision == "disagree-must-fix"
        assert result.overall_concerns == ["scope drift in commit 2"]

    @pytest.mark.asyncio
    async def test_empty_concerns_passes_through(self, tmp_path: Path) -> None:
        canned = FixerReviewOutput(
            mode="fixer-review",
            thread_validations=[
                ThreadValidation(
                    thread_id="t1", decision="agree-fix", reason="ok",
                ),
                ThreadValidation(
                    thread_id="t2", decision="agree-dismiss", reason="ok",
                ),
            ],
            overall_concerns=[],
        )
        llm = FakeLlmClient(agentic_session_script=[
            ("Smith's report", canned),
        ])
        result = await fixer_review_run(_input(tmp_path), llm)
        assert result.overall_concerns == []

    @pytest.mark.asyncio
    async def test_passes_smith_report_into_prompt(self, tmp_path: Path) -> None:
        """The user prompt must include thread_ids + actions from Smith's report."""
        canned = FixerReviewOutput(
            mode="fixer-review",
            thread_validations=[
                ThreadValidation(
                    thread_id="t1", decision="agree-fix", reason="ok",
                ),
                ThreadValidation(
                    thread_id="t2", decision="agree-dismiss", reason="ok",
                ),
            ],
        )
        llm = FakeLlmClient(agentic_session_script=[("Smith's report", canned)])
        await fixer_review_run(_input(tmp_path), llm)
        assert len(llm.session_calls) == 1
        user_prompt = llm.session_calls[0].user
        assert "t1" in user_prompt
        assert "t2" in user_prompt
        assert "fix" in user_prompt
        assert "dismiss-not-applicable" in user_prompt

    @pytest.mark.asyncio
    async def test_uses_agentic_session_not_call(self, tmp_path: Path) -> None:
        canned = FixerReviewOutput(mode="fixer-review", thread_validations=[
            ThreadValidation(thread_id="t1", decision="agree-fix", reason="ok"),
            ThreadValidation(thread_id="t2", decision="agree-dismiss", reason="ok"),
        ])
        llm = FakeLlmClient(agentic_session_script=[("Smith's report", canned)])
        await fixer_review_run(_input(tmp_path), llm)
        assert len(llm.session_calls) == 1
        assert len(llm.calls) == 0
