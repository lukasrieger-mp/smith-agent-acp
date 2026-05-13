"""run_spec_session — Smith's holistic spec-production session.

One agentic session per round. The agent reads the brief, examines the
target repo, and writes (or revises) the spec under
`docs/superpowers/specs/`. Returns the spec path it reported.
"""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from smith_acp.protocol import Finding
from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.services.smith_impl.prompts import (
    SPEC_SYSTEM_PROMPT,
    build_spec_user_prompt,
)
from smith_acp.shared.llm_client import LlmClient


class _SpecSessionOutput(BaseModel):
    """Smith's reply from one spec session."""
    model_config = STRICT_CONFIG

    artifact_path: str = Field(..., min_length=1)


async def run_spec_session(
    *,
    brief_path: Path,
    ticket_key: str,
    target_repo: Path,
    prior_artifact_path: Path | None,
    prior_findings: list[Finding] | None,
    round_num: int,
    llm: LlmClient,
) -> Path:
    """Run one round of Smith's spec session; return the produced spec path."""
    user_prompt = build_spec_user_prompt(
        brief_path=brief_path,
        ticket_key=ticket_key,
        prior_artifact_path=prior_artifact_path,
        prior_findings=prior_findings,
        round_num=round_num,
    )
    output = await llm.run_agentic_session(
        system=SPEC_SYSTEM_PROMPT,
        user=user_prompt,
        cwd=target_repo,
        output_type=_SpecSessionOutput,
    )
    return Path(output.artifact_path)
