"""TriageInput — anderson validates Smith's per-finding dismissal proposal."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class TriageInput(BaseModel):
    """Anderson validates Smith's per-finding dismissal proposal."""
    model_config = STRICT_CONFIG

    mode: Literal["triage"]
    thread_id: str = Field(..., min_length=1)
    finding_summary: str = Field(..., min_length=1)
    proposed_action: Literal["dismiss-not-applicable", "dismiss-not-worth-it"]
    smith_reasoning: str = Field(..., min_length=1)
    target_repo: Path
    worktree: Path
