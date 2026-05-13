"""run_plan_session — Smith's holistic plan-production session.

One agentic session per round. The agent reads the spec, examines the
target repo, and writes (or revises) the plan under
`docs/superpowers/plans/`. Returns the plan path it reported.
"""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from smith_acp.protocol import Finding
from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.services.smith_impl.prompts import (
    PLAN_SYSTEM_PROMPT,
    build_plan_user_prompt,
)
from smith_acp.shared.llm_client import LlmClient


class _PlanSessionOutput(BaseModel):
    """Smith's reply from one plan session."""
    model_config = STRICT_CONFIG

    artifact_path: str = Field(..., min_length=1)


async def run_plan_session(
    *,
    spec_path: Path,
    ticket_key: str,
    target_repo: Path,
    prior_artifact_path: Path | None,
    prior_findings: list[Finding] | None,
    round_num: int,
    llm: LlmClient,
) -> Path:
    """Run one round of Smith's plan session; return the produced plan path."""
    user_prompt = build_plan_user_prompt(
        spec_path=spec_path,
        ticket_key=ticket_key,
        prior_artifact_path=prior_artifact_path,
        prior_findings=prior_findings,
        round_num=round_num,
    )
    output = await llm.run_agentic_session(
        system=PLAN_SYSTEM_PROMPT,
        user=user_prompt,
        cwd=target_repo,
        output_type=_PlanSessionOutput,
    )
    return Path(output.artifact_path)
