"""Tests for FixerReviewOutput."""
from __future__ import annotations

from smith_acp.protocol import FixerReviewOutput, ThreadValidation


class TestFixerReviewOutput:
    def test_basic_construction(self) -> None:
        out = FixerReviewOutput(
            mode="fixer-review",
            thread_validations=[
                ThreadValidation(thread_id="PRRT_1", decision="agree-fix", reason="Correct.")
            ],
            overall_concerns=["Consider adding a unit test."],
        )
        assert out.mode == "fixer-review"
        assert len(out.thread_validations) == 1

    def test_defaults_to_empty_lists(self) -> None:
        out = FixerReviewOutput(mode="fixer-review")
        assert out.thread_validations == []
        assert out.overall_concerns == []

    def test_nested_thread_validations(self) -> None:
        validations = [
            ThreadValidation(thread_id=f"PRRT_{i}", decision="agree-dismiss", reason="n/a")
            for i in range(3)
        ]
        out = FixerReviewOutput(mode="fixer-review", thread_validations=validations)
        assert len(out.thread_validations) == 3
        assert out.thread_validations[2].thread_id == "PRRT_2"
