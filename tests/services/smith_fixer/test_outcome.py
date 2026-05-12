"""Tests for decide_outcome — 4-way outcome matrix."""
from __future__ import annotations

from smith_acp.services.smith_fixer.outcome import decide_outcome


class TestDecideOutcome:
    def test_converged_no_fixes_some_dismissals(self) -> None:
        result = decide_outcome(fix_count=0, dismiss_count=3, push_succeeded=True)
        assert result == "converged"

    def test_continuing_fixes_pushed(self) -> None:
        result = decide_outcome(fix_count=2, dismiss_count=1, push_succeeded=True)
        assert result == "continuing"

    def test_stuck_fixes_failed_to_push(self) -> None:
        result = decide_outcome(fix_count=2, dismiss_count=1, push_succeeded=False)
        assert result == "stuck"

    def test_degenerate_no_findings(self) -> None:
        result = decide_outcome(fix_count=0, dismiss_count=0, push_succeeded=True)
        assert result == "degenerate"

    def test_degenerate_with_no_push(self) -> None:
        result = decide_outcome(fix_count=0, dismiss_count=0, push_succeeded=False)
        assert result == "degenerate"

    def test_converged_with_failed_push_ignored(self) -> None:
        result = decide_outcome(fix_count=0, dismiss_count=2, push_succeeded=False)
        assert result == "converged"
