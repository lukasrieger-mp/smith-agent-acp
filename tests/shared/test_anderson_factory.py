"""Tests for AndersonFactory + FakeAndersonFactory."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    DiffReviewInput,
    Finding,
    FixerReviewInput,
    FixerReviewOutput,
    PlanReviewInput,
    PrReviewReport,
    ReviewFindings,
    SpecReviewInput,
    ThreadOutcome,
    ThreadValidation,
)
from smith_acp.shared.anderson_factory import (
    AndersonFactory,
    FakeAndersonFactory,
)


class TestFakeAndersonFactoryReviewMode:
    @pytest.mark.asyncio
    async def test_default_spec_returns_empty_findings(self) -> None:
        f = FakeAndersonFactory()
        result = await f.invoke(SpecReviewInput(
            mode="spec", artifact_path=Path("/r/s.md"),
            target_repo=Path("/r"), round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert result.findings == []

    @pytest.mark.asyncio
    async def test_default_plan_returns_empty_findings(self) -> None:
        f = FakeAndersonFactory()
        result = await f.invoke(PlanReviewInput(
            mode="plan", artifact_path=Path("/r/p.md"),
            target_repo=Path("/r"), round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert result.findings == []

    @pytest.mark.asyncio
    async def test_default_diff_returns_empty_findings(self) -> None:
        f = FakeAndersonFactory()
        result = await f.invoke(DiffReviewInput(
            mode="diff", git_range="HEAD~1...HEAD",
            target_repo=Path("/r"), worktree=Path("/r"), round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert result.findings == []

    @pytest.mark.asyncio
    async def test_register_review_returns_canned(self) -> None:
        f = FakeAndersonFactory()
        f.register_review(mode="spec", findings=ReviewFindings(
            mode="review",
            findings=[Finding(
                severity="high", confidence=90,
                location="x.md:1", issue="i", suggestion="s",
            )],
        ))
        result = await f.invoke(SpecReviewInput(
            mode="spec", artifact_path=Path("/r/s.md"),
            target_repo=Path("/r"), round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert len(result.findings) == 1

    @pytest.mark.asyncio
    async def test_register_review_queue_returns_in_order(self) -> None:
        f = FakeAndersonFactory()
        f.register_review_queue(mode="spec", findings_list=[
            ReviewFindings(mode="review", findings=[Finding(
                severity="high", confidence=90,
                location="x", issue="i", suggestion="s",
            )]),
            ReviewFindings(mode="review", findings=[]),
        ])
        r1 = await f.invoke(SpecReviewInput(
            mode="spec", artifact_path=Path("/r/s.md"),
            target_repo=Path("/r"), round=1,
        ))
        r2 = await f.invoke(SpecReviewInput(
            mode="spec", artifact_path=Path("/r/s.md"),
            target_repo=Path("/r"), round=2,
        ))
        assert isinstance(r1, ReviewFindings) and len(r1.findings) == 1
        assert isinstance(r2, ReviewFindings) and len(r2.findings) == 0


class TestFakeAndersonFactoryFixerReview:
    @pytest.mark.asyncio
    async def test_default_agrees_with_smith(self) -> None:
        factory = FakeAndersonFactory()
        smith_report = PrReviewReport(
            thread_outcomes=[
                ThreadOutcome(thread_id="t1", action="fix", reasoning="real bug"),
                ThreadOutcome(thread_id="t2", action="dismiss-not-applicable", reasoning="x"),
            ],
            files_edited=["src/foo.py"],
            summary="fixed t1, dismissed t2",
        )
        output = await factory.invoke(FixerReviewInput(
            mode="fixer-review",
            pr_number=891,
            smith_report=smith_report,
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
        ))
        assert isinstance(output, FixerReviewOutput)
        assert len(output.thread_validations) == 2
        assert output.thread_validations[0].decision == "agree-fix"
        assert output.thread_validations[1].decision == "agree-dismiss"

    @pytest.mark.asyncio
    async def test_register_fixer_review_returns_canned(self) -> None:
        factory = FakeAndersonFactory()
        canned = FixerReviewOutput(
            mode="fixer-review",
            thread_validations=[
                ThreadValidation(
                    thread_id="t1",
                    decision="disagree-must-fix",
                    reason="Smith missed severity",
                ),
            ],
            overall_concerns=["needs more tests"],
        )
        factory.register_fixer_review(pr_number=42, output=canned)
        output = await factory.invoke(FixerReviewInput(
            mode="fixer-review",
            pr_number=42,
            smith_report=PrReviewReport(),
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
        ))
        assert output is canned

    @pytest.mark.asyncio
    async def test_records_calls(self) -> None:
        factory = FakeAndersonFactory()
        await factory.invoke(FixerReviewInput(
            mode="fixer-review",
            pr_number=10,
            smith_report=PrReviewReport(),
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
        ))
        await factory.invoke(FixerReviewInput(
            mode="fixer-review",
            pr_number=20,
            smith_report=PrReviewReport(),
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
        ))
        assert len(factory.calls) == 2
        assert factory.calls[0].mode == "fixer-review"
        assert factory.calls[0].key == "10"
        assert factory.calls[1].mode == "fixer-review"
        assert factory.calls[1].key == "20"

    def test_protocol_check(self) -> None:
        f: AndersonFactory = FakeAndersonFactory()
        assert f is not None
