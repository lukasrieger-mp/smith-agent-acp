"""review_spec — Anderson's spec-mode review handler."""
from __future__ import annotations

from pydantic import BaseModel

from smith_acp.protocol import Finding, ReviewFindings, SpecReviewInput
from smith_acp.services.anderson.prompts import spec_review_prompt
from smith_acp.shared.llm_client import LlmClient


class _RawFinding(BaseModel):
    """LLM-returned finding before confidence/severity filtering.

    Severity and confidence come in untyped; we filter to the
    severity Literal and confidence >= 80 in code.
    """
    severity: str
    confidence: int
    location: str
    issue: str
    suggestion: str


class _RawReview(BaseModel):
    findings: list[_RawFinding]


_VALID_SEVERITIES = {"high", "medium", "low"}


async def review_spec(input: SpecReviewInput, llm: LlmClient) -> ReviewFindings:
    """Anderson reviews a spec document.

    Spec mode doesn't load CLAUDE.md — the spec is repo-architectural,
    not code review. The base persona + spec lens is sufficient context.

    Returns ReviewFindings with the confidence >= 80 filter applied AND
    invalid severities (anything outside high/medium/low) dropped.
    """
    artifact_content = input.artifact_path.read_text()
    system, user = spec_review_prompt(input, artifact_content=artifact_content)
    raw = await llm.call(system=system, user=user, output_type=_RawReview)

    filtered: list[Finding] = []
    for f in raw.findings:
        if f.severity not in _VALID_SEVERITIES:
            continue
        if not 80 <= f.confidence <= 100:
            continue
        # severity is now narrowed to a valid Literal value at runtime;
        # construct the typed Finding (pydantic will re-validate)
        filtered.append(Finding(
            severity=f.severity,  # type: ignore[arg-type]  # validated by _VALID_SEVERITIES check
            confidence=f.confidence,
            location=f.location,
            issue=f.issue,
            suggestion=f.suggestion,
        ))

    return ReviewFindings(mode="review", findings=filtered)
