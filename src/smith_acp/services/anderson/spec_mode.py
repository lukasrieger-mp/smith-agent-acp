"""review_spec — Anderson's spec-mode agentic review handler."""
from __future__ import annotations

from smith_acp.protocol import ReviewFindings, SpecReviewInput
from smith_acp.services.anderson.prompts import spec_review_prompt
from smith_acp.shared.llm_client import LlmClient


async def review_spec(input: SpecReviewInput, llm: LlmClient) -> ReviewFindings:
    """Anderson reviews a spec — agentic session, full tool access.

    The Finding pydantic schema constrains severity ∈ {high,medium,low}
    and confidence ∈ [80, 100]; if the agent emits an invalid finding,
    pydantic raises ValidationError at parse time.
    """
    system, user = spec_review_prompt(input)
    return await llm.run_agentic_session(
        system=system,
        user=user,
        cwd=input.target_repo,
        output_type=ReviewFindings,
    )
