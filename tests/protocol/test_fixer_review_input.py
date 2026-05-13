"""Tests for FixerReviewInput."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.protocol import FixerReviewInput, PrReviewReport


class TestFixerReviewInput:
    def test_basic_construction(self) -> None:
        inp = FixerReviewInput(
            mode="fixer-review",
            pr_number=42,
            smith_report=PrReviewReport(summary="All good."),
            target_repo=Path("/repos/myrepo"),
            worktree=Path("/repos/myrepo/.smith/worktrees/wt1"),
        )
        assert inp.pr_number == 42
        assert inp.mode == "fixer-review"

    def test_pr_number_must_be_positive(self) -> None:
        with pytest.raises(ValidationError):
            FixerReviewInput(
                mode="fixer-review",
                pr_number=0,
                smith_report=PrReviewReport(),
                target_repo=Path("/repos/x"),
                worktree=Path("/repos/x/wt"),
            )

    def test_mode_must_be_fixer_review(self) -> None:
        with pytest.raises(ValidationError):
            FixerReviewInput.model_validate({
                "mode": "triage",
                "pr_number": 1,
                "smith_report": {},
                "target_repo": "/repos/x",
                "worktree": "/repos/x/wt",
            })
