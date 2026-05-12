"""Tests for Escalate decision."""
from __future__ import annotations

from smith_acp.watchdog import Escalate


class TestEscalate:
    def test_basic(self) -> None:
        e = Escalate(
            pr_number=891,
            summary_comment="Smith fix loop reached 5 rounds without converging.",
        )
        assert e.label == "needs-human-attention"
        assert e.pr_number == 891
