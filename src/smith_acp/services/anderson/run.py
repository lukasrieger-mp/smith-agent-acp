"""anderson_run — top-level Anderson worker entry point.

One ACP run = one review. Dispatches by mode via pattern match
on the discriminated union.
"""
from __future__ import annotations

from typing import assert_never

from smith_acp.protocol import (
    AndersonInput,
    AndersonOutput,
    DiffReviewInput,
    FixerReviewInput,
    PlanReviewInput,
    SpecReviewInput,
)
from smith_acp.services.anderson.diff_mode import review_diff
from smith_acp.services.anderson.fixer_review_mode import fixer_review_run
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
            return await fixer_review_run(input, llm)
        case _ as unreachable:
            assert_never(unreachable)
