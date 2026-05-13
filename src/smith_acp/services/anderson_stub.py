"""Stub anderson worker — returns empty findings."""
from __future__ import annotations

from smith_acp.protocol import AndersonInput, AndersonOutput, ReviewFindings


def anderson_stub(input: AndersonInput) -> AndersonOutput:
    """Return empty findings — Phase 2 stub."""
    del input
    return ReviewFindings(mode="review", findings=[])
