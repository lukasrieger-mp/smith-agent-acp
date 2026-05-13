"""review_diff — Anderson's diff-mode agentic review handler."""
from __future__ import annotations

from smith_acp.protocol import DiffReviewInput, ReviewFindings
from smith_acp.services.anderson.prompts import diff_review_prompt
from smith_acp.shared import load_claude_md_hierarchy
from smith_acp.shared.llm_client import LlmClient


async def review_diff(input: DiffReviewInput, llm: LlmClient) -> ReviewFindings:
    """Anderson reviews a git diff — agentic session, full tool access.

    The agent runs `git diff` itself via Bash; no subprocess pre-fetch.
    CLAUDE.md hierarchy is loaded once and injected into the system
    prompt so the agent doesn't have to discover it.
    """
    claude_md = load_claude_md_hierarchy(
        worktree=input.worktree,
        target_repo=input.target_repo,
    )
    system, user = diff_review_prompt(input, claude_md=claude_md)
    return await llm.run_agentic_session(
        system=system,
        user=user,
        cwd=input.worktree,
        output_type=ReviewFindings,
    )
