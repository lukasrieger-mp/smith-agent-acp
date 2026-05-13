"""review_plan — Anderson's plan-mode agentic review handler."""
from __future__ import annotations

from smith_acp.protocol import PlanReviewInput, ReviewFindings
from smith_acp.services.anderson.prompts import plan_review_prompt
from smith_acp.shared.llm_client import LlmClient


async def review_plan(input: PlanReviewInput, llm: LlmClient) -> ReviewFindings:
    """Anderson reviews a plan — agentic session, full tool access."""
    system, user = plan_review_prompt(input)
    return await llm.run_agentic_session(
        system=system,
        user=user,
        cwd=input.target_repo,
        output_type=ReviewFindings,
    )
