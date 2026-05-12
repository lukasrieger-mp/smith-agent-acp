"""review_plan — Anderson's plan-mode review handler."""
from __future__ import annotations

from pydantic import BaseModel

from smith_acp.protocol import Finding, PlanReviewInput, ReviewFindings
from smith_acp.services.anderson.prompts import plan_review_prompt
from smith_acp.shared.llm_client import LlmClient


class _RawFinding(BaseModel):
    """LLM-returned finding before confidence/severity filtering."""
    severity: str
    confidence: int
    location: str
    issue: str
    suggestion: str


class _RawReview(BaseModel):
    findings: list[_RawFinding]


_VALID_SEVERITIES = {"high", "medium", "low"}


async def review_plan(input: PlanReviewInput, llm: LlmClient) -> ReviewFindings:
    """Anderson reviews an implementation plan.

    Plan mode doesn't load CLAUDE.md — the plan is a doc, not code.
    """
    artifact_content = input.artifact_path.read_text()
    system, user = plan_review_prompt(input, artifact_content=artifact_content)
    raw = await llm.call(system=system, user=user, output_type=_RawReview)

    filtered: list[Finding] = []
    for f in raw.findings:
        if f.severity not in _VALID_SEVERITIES:
            continue
        if not 80 <= f.confidence <= 100:
            continue
        filtered.append(Finding(
            severity=f.severity,  # type: ignore[arg-type]
            confidence=f.confidence,
            location=f.location,
            issue=f.issue,
            suggestion=f.suggestion,
        ))

    return ReviewFindings(mode="review", findings=filtered)
