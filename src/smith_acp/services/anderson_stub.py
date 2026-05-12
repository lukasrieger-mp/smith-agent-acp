"""Stub anderson worker — returns empty findings."""
from __future__ import annotations

from smith_acp.protocol import (
    AndersonInput,
    AndersonOutput,
    ReviewFindings,
    TriageDecision,
    TriageInput,
)


def anderson_stub(input: AndersonInput) -> AndersonOutput:
    """Return empty findings (or a drop decision for triage mode) — Phase 2 stub."""
    if isinstance(input, TriageInput):
        return TriageDecision(
            mode="triage",
            decision="drop",
            reason="stub: would actually evaluate",
        )
    return ReviewFindings(mode="review", findings=[])
