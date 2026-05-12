"""triage_dismissal — Anderson's triage-mode handler.

Smith proposes to dismiss a review finding; Anderson validates the
dismissal. Default-to-hold: ambiguous LLM output maps to hold, not drop.
"""
from __future__ import annotations

from pydantic import BaseModel

from smith_acp.protocol import TriageDecision, TriageInput
from smith_acp.services.anderson.prompts import triage_prompt
from smith_acp.shared import load_claude_md_hierarchy
from smith_acp.shared.llm_client import LlmClient


class _RawTriage(BaseModel):
    """Untyped decision from the LLM; we validate below."""
    decision: str
    reason: str


_VALID_DECISIONS = {"drop", "hold", "escalate"}


async def triage_dismissal(input: TriageInput, llm: LlmClient) -> TriageDecision:
    """Validate Smith's dismissal proposal.

    Phase 3 implementation: code_context is left empty for now (Smith's
    reasoning + finding_summary carries most of the signal). A future
    Phase 3.x iteration could parse the thread's path/line out of
    finding_summary or thread metadata and inject the actual code at
    that location — but that requires GitHub thread metadata we don't
    have at this layer.
    """
    claude_md = load_claude_md_hierarchy(
        worktree=input.worktree,
        target_repo=input.target_repo,
    )
    system, user = triage_prompt(
        input,
        code_context="",  # see docstring
        claude_md=claude_md,
    )
    raw = await llm.call(system=system, user=user, output_type=_RawTriage)

    if raw.decision in _VALID_DECISIONS:
        # Narrow at runtime; pyright can't track set membership of Literals
        return TriageDecision(
            mode="triage",
            decision=raw.decision,  # type: ignore[arg-type]
            reason=raw.reason,
        )

    # Default to hold on any invalid decision (per Anderson's "default-to-hold" rule)
    return TriageDecision(
        mode="triage",
        decision="hold",
        reason=(
            f"Anderson returned an invalid/ambiguous decision "
            f"({raw.decision!r}); defaulting to hold per the persona rule."
        ),
    )
