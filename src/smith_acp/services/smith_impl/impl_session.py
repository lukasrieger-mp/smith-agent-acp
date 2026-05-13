"""run_impl_session — Smith's holistic implementation session.

One agentic session per round. The agent reads the plan, makes edits in
the worktree, and (if not confident) iterates ./quality-check.sh until
clean. Returns the typed session output containing summary + files_edited
+ pr_title + pr_body. The worktree IS the artifact for the diff review;
the typed output drives downstream PR construction.

The `confident` flag picks the system prompt:
  - default: instructs the agent to run ./quality-check.sh and iterate
  - confident: instructs the agent to skip ./quality-check.sh
"""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from smith_acp.protocol import Finding
from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.services.smith_impl.prompts import (
    IMPL_SYSTEM_PROMPT_CONFIDENT,
    IMPL_SYSTEM_PROMPT_DEFAULT,
    build_impl_user_prompt,
)
from smith_acp.shared.llm_client import LlmClient


class ImplSessionOutput(BaseModel):
    """Smith's reply from one impl session."""
    model_config = STRICT_CONFIG

    summary: str = Field(default="")
    files_edited: list[str] = Field(default_factory=lambda: [])
    pr_title: str = Field(..., min_length=1)
    pr_body: str = Field(..., min_length=1)


async def run_impl_session(
    *,
    plan_path: Path,
    ticket_key: str,
    worktree: Path,
    confident: bool,
    prior_findings: list[Finding] | None,
    round_num: int,
    llm: LlmClient,
) -> ImplSessionOutput:
    """Run one round of Smith's impl session. The worktree IS the artifact."""
    system = (
        IMPL_SYSTEM_PROMPT_CONFIDENT if confident else IMPL_SYSTEM_PROMPT_DEFAULT
    )
    user_prompt = build_impl_user_prompt(
        plan_path=plan_path,
        worktree=worktree,
        ticket_key=ticket_key,
        prior_findings=prior_findings,
        round_num=round_num,
    )
    return await llm.run_agentic_session(
        system=system,
        user=user_prompt,
        cwd=worktree,
        output_type=ImplSessionOutput,
    )
