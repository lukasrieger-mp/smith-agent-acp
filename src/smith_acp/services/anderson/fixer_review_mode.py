"""fixer_review_mode — Anderson's holistic review of Smith's PR-fix session.

Anderson runs as an agentic session with full tool/skill access:
reads files in the worktree, runs git diff, greps the codebase,
invokes any installed skill for adversarial reasoning. Returns a
typed FixerReviewOutput with per-thread validation + cross-thread
concerns.
"""
from __future__ import annotations

from smith_acp.protocol import FixerReviewInput, FixerReviewOutput
from smith_acp.services.anderson.prompts import fixer_review_prompt
from smith_acp.shared.llm_client import LlmClient


async def fixer_review_run(
    input: FixerReviewInput, llm: LlmClient,
) -> FixerReviewOutput:
    """Run Anderson's holistic fixer-review session."""
    system, user = fixer_review_prompt(input)
    return await llm.run_agentic_session(
        system=system,
        user=user,
        cwd=input.worktree,
        output_type=FixerReviewOutput,
    )
