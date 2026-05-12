"""anderson_run — top-level Anderson worker entry point.

One ACP run = one review or one triage decision. Dispatches by mode
via pattern match on the discriminated union.
"""
from __future__ import annotations

from smith_acp.protocol import (
    AndersonInput,
    AndersonOutput,
    DiffReviewInput,
    PlanReviewInput,
    SpecReviewInput,
    TriageInput,
)
from smith_acp.services.anderson.diff_mode import review_diff
from smith_acp.services.anderson.plan_mode import review_plan
from smith_acp.services.anderson.spec_mode import review_spec
from smith_acp.services.anderson.triage_mode import triage_dismissal
from smith_acp.shared.llm_client import LlmClient


async def anderson_run(input: AndersonInput, llm: LlmClient) -> AndersonOutput:
    """Dispatch by mode. The discriminated union makes this exhaustive."""
    match input:
        case SpecReviewInput():
            return await review_spec(input, llm)
        case PlanReviewInput():
            return await review_plan(input, llm)
        case DiffReviewInput():
            return await review_diff(input, llm)
        case TriageInput():
            return await triage_dismissal(input, llm)
