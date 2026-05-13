"""Tests for PrReviewReport."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from smith_acp.protocol import PrReviewReport, ThreadOutcome


class TestPrReviewReport:
    def test_basic_construction(self) -> None:
        report = PrReviewReport(
            thread_outcomes=[
                ThreadOutcome(thread_id="PRRT_1", action="fix", reasoning="Missing null check.")
            ],
            files_edited=["src/Foo.kt"],
            summary="Fixed one issue.",
        )
        assert len(report.thread_outcomes) == 1
        assert report.files_edited == ["src/Foo.kt"]

    def test_defaults_to_empty_lists(self) -> None:
        report = PrReviewReport()
        assert report.thread_outcomes == []
        assert report.files_edited == []
        assert report.summary == ""

    def test_extra_field_rejected(self) -> None:
        with pytest.raises(ValidationError):
            PrReviewReport.model_validate({"unexpected": "field"})

    def test_nested_thread_outcomes(self) -> None:
        outcomes = [
            ThreadOutcome(thread_id=f"PRRT_{i}", action="dismiss-not-applicable", reasoning="n/a")
            for i in range(3)
        ]
        report = PrReviewReport(thread_outcomes=outcomes)
        assert len(report.thread_outcomes) == 3
        assert report.thread_outcomes[0].thread_id == "PRRT_0"
