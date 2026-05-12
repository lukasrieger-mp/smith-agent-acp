"""Tests for ReviewFindings."""
from __future__ import annotations

from smith_acp.protocol import Finding, ReviewFindings


class TestReviewFindings:
    def test_empty_findings_is_valid(self) -> None:
        result = ReviewFindings(mode="review", findings=[])
        assert result.findings == []

    def test_multiple_findings(self) -> None:
        result = ReviewFindings(
            mode="review",
            findings=[
                Finding(
                    severity="high", confidence=90, location="a:1", issue="x", suggestion="y",
                ),
                Finding(
                    severity="medium", confidence=85, location="b:2", issue="x", suggestion="y",
                ),
            ],
        )
        assert len(result.findings) == 2
