"""AndersonOutput — discriminated union of anderson reply shapes."""
from __future__ import annotations

from smith_acp.protocol.review_findings import ReviewFindings
from smith_acp.protocol.triage_decision import TriageDecision

AndersonOutput = ReviewFindings | TriageDecision
