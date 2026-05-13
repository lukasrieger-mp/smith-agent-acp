"""FixerReviewInput — Anderson input for holistic fixer review."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.protocol.pr_review_report import PrReviewReport


class FixerReviewInput(BaseModel):
    """Anderson reviews Smith's full PrReviewReport against the worktree."""

    model_config = STRICT_CONFIG

    mode: Literal["fixer-review"]
    pr_number: int = Field(..., gt=0)
    smith_report: PrReviewReport
    target_repo: Path
    worktree: Path
