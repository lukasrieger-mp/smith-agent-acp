"""Triage classifier — LLM-decide whether to fix or dismiss one review thread.

Output is one of three actions:
  - fix: real issue worth changing code for
  - dismiss-not-applicable: misreads the code or refers to unrelated stuff
  - dismiss-not-worth-it: technically valid but the fix would regress code quality

Default-to-fix on invalid output: erring on doing the work is safer
than silently dismissing review feedback. Anderson's triage validation
will reject lazy dismissals separately.
"""
from __future__ import annotations

from typing import Literal, cast

from pydantic import BaseModel, ConfigDict

from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.shared.llm_client import LlmClient


class _RawClassification(BaseModel):
    """Untyped action from the LLM; validated below."""
    action: str
    reasoning: str


TriageActionLiteral = Literal["fix", "dismiss-not-applicable", "dismiss-not-worth-it"]


class TriageAction(BaseModel):
    """Smith's typed classification of one thread."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    action: TriageActionLiteral
    reasoning: str


_VALID_ACTIONS: frozenset[str] = frozenset(
    {"fix", "dismiss-not-applicable", "dismiss-not-worth-it"}
)


_CLASSIFY_SYSTEM_PROMPT = (
    "You are Smith, classifying one PR review thread. "
    "Decide ONE of three actions:\n"
    "- fix: real, applicable, worth changing code for\n"
    "- dismiss-not-applicable: misreads code or refers to unrelated work\n"
    "- dismiss-not-worth-it: technically valid but fix would regress idiomatic "
    "design, code size, or reader cognition\n\n"
    "Default to fix when in doubt. Be critical of suggestions, but err on the side "
    "of doing the work — Anderson validates dismissals separately."
)


async def classify_thread(
    *,
    thread: ReviewThread,
    llm: LlmClient,
) -> TriageAction:
    """Classify one thread via an LLM call."""
    line_suffix = f":{thread.line}" if thread.line else ""
    user_prompt = (
        f"Thread on {thread.path}{line_suffix} from {thread.author}:\n\n"
        f"{thread.body}\n\n"
        "Please classify this thread (action + reasoning)."
    )
    raw = await llm.call(
        system=_CLASSIFY_SYSTEM_PROMPT,
        user=user_prompt,
        output_type=_RawClassification,
    )

    if raw.action in _VALID_ACTIONS:
        return TriageAction(
            action=cast(TriageActionLiteral, raw.action),
            reasoning=raw.reasoning,
        )

    return TriageAction(
        action="fix",
        reasoning=(
            f"LLM returned ambiguous/invalid action {raw.action!r}; "
            f"defaulting to fix. Original reasoning: {raw.reasoning}"
        ),
    )
