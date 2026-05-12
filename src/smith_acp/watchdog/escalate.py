"""Escalate — decision: label the PR and post the summary comment."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Escalate(BaseModel):
    """The dispatcher should label the PR and post the summary comment."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    pr_number: int = Field(..., gt=0)
    label: str = "needs-human-attention"
    summary_comment: str = Field(..., min_length=1)
