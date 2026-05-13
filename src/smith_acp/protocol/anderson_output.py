"""AndersonOutput — discriminated union of anderson reply shapes."""
from __future__ import annotations

from smith_acp.protocol.fixer_review_output import FixerReviewOutput
from smith_acp.protocol.review_findings import ReviewFindings

AndersonOutput = ReviewFindings | FixerReviewOutput
