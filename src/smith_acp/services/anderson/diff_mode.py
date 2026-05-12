"""review_diff — Anderson's diff-mode review handler."""
from __future__ import annotations

import subprocess

from smith_acp.protocol import DiffReviewInput, Finding, ReviewFindings
from smith_acp.services.anderson.prompts import diff_review_prompt
from smith_acp.services.anderson.spec_mode import (
    _VALID_SEVERITIES,  # pyright: ignore[reportPrivateUsage]
    _RawReview,  # reuse the raw-finding schema  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.shared import load_claude_md_hierarchy
from smith_acp.shared.llm_client import LlmClient


async def review_diff(input: DiffReviewInput, llm: LlmClient) -> ReviewFindings:
    """Anderson reviews a git diff.

    Loads the target repo's CLAUDE.md hierarchy (worktree → target) and
    runs `git diff <range>` to get the diff text. The LLM gets the
    diff in the user prompt and CLAUDE.md conventions in the system
    prompt.
    """
    claude_md = load_claude_md_hierarchy(
        worktree=input.worktree,
        target_repo=input.target_repo,
    )

    diff_proc = subprocess.run(
        ["git", "diff", input.git_range],
        cwd=input.worktree,
        check=True,
        capture_output=True,
        text=True,
    )
    diff_text = diff_proc.stdout

    system, user = diff_review_prompt(
        input,
        diff_text=diff_text,
        claude_md=claude_md,
    )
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
