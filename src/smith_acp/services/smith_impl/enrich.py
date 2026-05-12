"""enrich_brief — write a brief.md file for the ticket via one LLM call.

Production: the LLM call reads JIRA ticket details + repo context and produces
a brief. Phase 5 uses an injected callable so the test can short-circuit
the LLM round-trip.
"""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from smith_acp.shared.llm_client import LlmClient


class _BriefDraft(BaseModel):
    """Pydantic envelope around the LLM-produced brief markdown."""
    body: str


_BRIEF_SYSTEM_PROMPT = (
    "You are Smith, writing a one-paragraph brief for the implementation team. "
    "Capture the ticket's user-facing intent, the constraint set, and any "
    "non-obvious context. Output markdown."
)


async def enrich_brief(*, ticket_key: str, brief_dir: Path, llm: LlmClient) -> Path:
    """Produce a brief.md file in brief_dir; return its path."""
    user_prompt = (
        f"Ticket {ticket_key} — write the brief (one paragraph in markdown)."
    )
    draft = await llm.call(
        system=_BRIEF_SYSTEM_PROMPT,
        user=user_prompt,
        output_type=_BriefDraft,
    )
    brief_path = brief_dir / "brief.md"
    brief_path.write_text(draft.body)
    return brief_path
