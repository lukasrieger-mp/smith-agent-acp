"""Tests for FixerOutcome."""
from __future__ import annotations

from smith_acp.protocol import FixerOutcome, ThreadEscalation


class TestFixerOutcome:
    def test_converged_with_counts(self) -> None:
        outcome = FixerOutcome(
            result="converged",
            fix_count=0,
            dismiss_count=3,
        )
        assert outcome.escalations == []

    def test_with_escalations(self) -> None:
        outcome = FixerOutcome(
            result="continuing",
            fix_count=2,
            dismiss_count=1,
            escalations=[
                ThreadEscalation(thread_id="PRRT_x", reason="needs cross-team input"),
            ],
        )
        assert len(outcome.escalations) == 1
