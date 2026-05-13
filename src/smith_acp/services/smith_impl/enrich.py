"""enrich_brief — write a brief.md file for the ticket via one agentic session.

The agent has full tool access: it can grep the target repo, reference
CLAUDE.md, and read past tickets/PRs/specs while drafting. Output is a
minimal markdown body (extensible later).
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
    "non-obvious context. Output markdown.\n\n"
    "You have FULL Claude Code tool access and every installed plugin/skill. "
    "STRONGLY RECOMMENDED: use Read/Grep/Glob to examine the target repository "
    "(especially CLAUDE.md and recent PRs/specs) for context before drafting. "
    "You may use any other tool or skill that helps.\n\n"
    "When done, emit a single JSON `_BriefDraft` object whose `body` field is "
    "the markdown brief. The JSON is the LAST thing you write — no prose after it."
)


async def enrich_brief(
    *,
    ticket_key: str,
    brief_dir: Path,
    target_repo: Path,
    llm: LlmClient,
) -> Path:
    """Produce a brief.md file in brief_dir; return its path."""
    user_prompt = (
        f"Ticket {ticket_key} — write the brief (one paragraph in markdown). "
        f"Examine the target repository at {target_repo} for context."
    )
    draft = await llm.run_agentic_session(
        system=_BRIEF_SYSTEM_PROMPT,
        user=user_prompt,
        cwd=target_repo,
        output_type=_BriefDraft,
    )
    brief_path = brief_dir / "brief.md"
    brief_path.write_text(draft.body)
    return brief_path
