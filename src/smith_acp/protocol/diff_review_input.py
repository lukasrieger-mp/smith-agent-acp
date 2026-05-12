"""DiffReviewInput — anderson review request for a git diff range."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class DiffReviewInput(BaseModel):
    """Anderson reviews a git diff range."""
    model_config = STRICT_CONFIG

    mode: Literal["diff"]
    git_range: str = Field(..., min_length=1)
    target_repo: Path
    worktree: Path
    round: int = Field(..., ge=1, le=3)
