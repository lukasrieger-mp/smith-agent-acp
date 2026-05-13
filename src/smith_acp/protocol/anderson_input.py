"""AndersonInput — discriminated union of review-request inputs."""
from __future__ import annotations

from smith_acp.protocol.diff_review_input import DiffReviewInput
from smith_acp.protocol.fixer_review_input import FixerReviewInput
from smith_acp.protocol.plan_review_input import PlanReviewInput
from smith_acp.protocol.spec_review_input import SpecReviewInput

AndersonInput = (
    SpecReviewInput | PlanReviewInput | DiffReviewInput | FixerReviewInput
)
"""Discriminated union the anderson agent dispatches on at run-start."""
