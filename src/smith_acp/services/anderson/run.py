"""anderson_run — top-level Anderson worker entry point.

One ACP run = one review. Dispatches by mode via pattern match
on the discriminated union.

NOTE: FixerReviewInput routing is added in P4.5-T6.
"""
from __future__ import annotations

from smith_acp.protocol import (
    AndersonInput,
    AndersonOutput,
    DiffReviewInput,
    FixerReviewInput,
    PlanReviewInput,
    SpecReviewInput,
)
from smith_acp.services.anderson.diff_mode import review_diff
from smith_acp.services.anderson.plan_mode import review_plan
from smith_acp.services.anderson.spec_mode import review_spec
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
        case FixerReviewInput():
            # TODO P4.5-T6: add fixer-review routing
            raise NotImplementedError("FixerReviewInput routing added in P4.5-T6")
