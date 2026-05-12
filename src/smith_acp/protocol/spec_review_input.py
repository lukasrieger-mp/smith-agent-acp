"""SpecReviewInput — anderson review request for a spec markdown file."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class SpecReviewInput(BaseModel):
    """Anderson reviews a spec markdown file."""
    model_config = STRICT_CONFIG

    mode: Literal["spec"]
    artifact_path: Path
    target_repo: Path
    round: int = Field(..., ge=1, le=3)
