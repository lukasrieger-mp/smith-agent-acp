"""FixPrRoundInput — input to the smith-fixer worker."""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class FixPrRoundInput(BaseModel):
    """Input to the smith-fixer worker — one round of PR review feedback."""
    model_config = STRICT_CONFIG

    pr_number: int = Field(..., gt=0)
    branch: str = Field(..., min_length=1)
    target_repo: Path
    worktree: Path
    dry_run: bool = False
