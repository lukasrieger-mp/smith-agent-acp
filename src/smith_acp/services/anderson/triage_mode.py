"""triage_dismissal — Anderson's triage-mode handler.

Smith proposes to dismiss a review finding; Anderson validates the
dismissal. Default-to-hold: ambiguous LLM output maps to hold, not drop.

NOTE: triage mode is being removed in P4.5-T6. This file is kept as-is
until that task; the prompt builder is inlined here so prompts.py no
longer needs to export triage_prompt.
"""
from __future__ import annotations

from pydantic import BaseModel

from smith_acp.protocol import TriageDecision, TriageInput
from smith_acp.services.anderson.prompts import (
    _claude_md_section,  # pyright: ignore[reportPrivateUsage]
    base_anderson_prompt,
)
from smith_acp.shared import ClaudeMdContext, load_claude_md_hierarchy
from smith_acp.shared.llm_client import LlmClient

_TRIAGE_LENS = (
    "## Triage mode\n\n"
    "Smith is proposing to dismiss a review finding (either 'not applicable' or "
    "'not worth fixing'). You decide whether the dismissal stands.\n\n"
    "Three possible decisions:\n"
    "- drop: the dismissal is approved; Smith doesn't need to fix\n"
    "- hold: Smith's reasoning is insufficient; he must fix the finding\n"
    "- escalate: the finding is genuinely beyond your judgement (e.g., needs cross-team input)\n\n"
    "Default to hold. When unsure, hold. The cost of a wrong drop (real issue ships) "
    "exceeds the cost of a wrong hold (Smith does extra work). Drop only when you can "
    "positively justify it — read the code at the cited line, verify Smith's reasoning, "
    "then approve.\n\n"
    "For 'dismiss-not-worth-it' (aesthetic/idiom dismissals): the bar is HIGH. Acceptable "
    "dismissals: actively-bad suggestions (splitting a coherent function), suggestions "
    "contradicting the existing style, suggestions whose fix is larger than the issue."
)


def _triage_prompt(
    input: TriageInput,
    *,
    code_context: str,
    claude_md: ClaudeMdContext,
) -> tuple[str, str]:
    """Build (system, user) for a triage-mode review (validate Smith's dismissal)."""
    system = f"{base_anderson_prompt()}\n\n{_TRIAGE_LENS}{_claude_md_section(claude_md)}"
    user = (
        f"Smith wants to dismiss review thread {input.thread_id}.\n\n"
        f"Finding (one-line summary): {input.finding_summary}\n\n"
        f"Smith's proposed action: {input.proposed_action}\n\n"
        f"Smith's reasoning:\n{input.smith_reasoning}\n\n"
        f"Code context at the cited location:\n"
        "--- BEGIN CODE ---\n"
        f"{code_context}\n"
        "--- END CODE ---\n\n"
        "Return your triage decision."
    )
    return system, user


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
    system, user = _triage_prompt(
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
