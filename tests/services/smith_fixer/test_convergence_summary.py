"""Tests for render_convergence_summary."""
from __future__ import annotations

from smith_acp.services.smith_fixer.convergence_summary import (
    render_convergence_summary,
)


class TestRenderConvergenceSummary:
    def test_includes_counts(self) -> None:
        text = render_convergence_summary(
            rounds=3,
            fix_total=4,
            dismiss_total=7,
        )
        assert "3 round" in text
        assert "4" in text
        assert "7" in text
        assert "converged" in text.lower() or "ready for human review" in text.lower()

    def test_singular_round_grammar(self) -> None:
        text = render_convergence_summary(
            rounds=1,
            fix_total=0,
            dismiss_total=2,
        )
        assert "1 round" in text
