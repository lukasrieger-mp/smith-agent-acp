"""AndersonInput — discriminated union of review-request inputs."""
from __future__ import annotations

from smith_acp.protocol.diff_review_input import DiffReviewInput
from smith_acp.protocol.plan_review_input import PlanReviewInput
from smith_acp.protocol.spec_review_input import SpecReviewInput
from smith_acp.protocol.triage_input import TriageInput

AndersonInput = SpecReviewInput | PlanReviewInput | DiffReviewInput | TriageInput
"""Discriminated union the anderson agent dispatches on at run-start."""
