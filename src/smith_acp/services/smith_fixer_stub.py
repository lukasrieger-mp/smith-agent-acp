"""Stub smith-fixer worker — returns a canned converged outcome."""
from __future__ import annotations

from smith_acp.protocol import FixerOutcome, FixPrRoundInput


def smith_fixer_stub(_input: FixPrRoundInput) -> FixerOutcome:
    """Return a canned converged outcome — Phase 2 stub."""
    return FixerOutcome(
        result="converged",
        fix_count=0,
        dismiss_count=0,
    )
