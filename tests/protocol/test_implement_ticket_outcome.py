"""Tests for ImplementTicketOutcome."""
from __future__ import annotations

from smith_acp.protocol import ImplementTicketOutcome


class TestImplementTicketOutcome:
    def test_success(self) -> None:
        outcome = ImplementTicketOutcome(
            result="success",
            pr_url="https://github.com/x/y/pull/1",
            log_entries=[],
        )
        assert outcome.result == "success"
        assert outcome.reason is None

    def test_stuck_with_reason(self) -> None:
        outcome = ImplementTicketOutcome(
            result="stuck",
            reason="spec gate not converging after 3 rounds",
            log_entries=[],
        )
        assert outcome.reason == "spec gate not converging after 3 rounds"
