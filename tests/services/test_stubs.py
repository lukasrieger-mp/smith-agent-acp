"""Tests for the stub worker callables — they return canned outcomes."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import (
    DiffReviewInput,
    FixerOutcome,
    FixPrRoundInput,
    ImplementTicketInput,
    ImplementTicketOutcome,
    ReviewFindings,
)
from smith_acp.services.anderson_stub import anderson_stub
from smith_acp.services.smith_fixer_stub import smith_fixer_stub
from smith_acp.services.smith_impl_stub import smith_impl_stub


class TestSmithImplStub:
    def test_returns_success_outcome(self) -> None:
        outcome = smith_impl_stub(ImplementTicketInput(
            ticket_key="APP-1",
            target_repo=Path("/r"),
            branch="b",
            worktree=Path("/r/wt"),
        ))
        assert isinstance(outcome, ImplementTicketOutcome)
        assert outcome.result == "success"
        assert outcome.pr_url is not None


class TestSmithFixerStub:
    def test_returns_converged(self) -> None:
        outcome = smith_fixer_stub(FixPrRoundInput(
            pr_number=42,
            branch="b",
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
        ))
        assert isinstance(outcome, FixerOutcome)
        assert outcome.result == "converged"


class TestAndersonStub:
    def test_returns_empty_findings_for_diff_mode(self) -> None:
        result = anderson_stub(DiffReviewInput(
            mode="diff",
            git_range="origin/develop...HEAD",
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
            round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert result.findings == []
