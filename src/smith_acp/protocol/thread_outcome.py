"""ThreadOutcome — Smith's classification + reasoning for one review thread."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class ThreadOutcome(BaseModel):
    """Smith's per-thread classification + reasoning."""

    model_config = STRICT_CONFIG

    thread_id: str = Field(..., min_length=1)
    action: Literal["fix", "dismiss-not-applicable", "dismiss-not-worth-it"]
    reasoning: str = Field(..., min_length=1)
