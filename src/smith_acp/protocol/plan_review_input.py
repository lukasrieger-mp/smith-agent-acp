"""PlanReviewInput — anderson review request for a plan markdown file."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class PlanReviewInput(BaseModel):
    """Anderson reviews a plan markdown file."""
    model_config = STRICT_CONFIG

    mode: Literal["plan"]
    artifact_path: Path
    target_repo: Path
    round: int = Field(..., ge=1, le=3)
