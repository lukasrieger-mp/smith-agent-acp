"""Finding — a single review finding from anderson, post-confidence-filter."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class Finding(BaseModel):
    """A single review finding from anderson, post-confidence-filter."""
    model_config = STRICT_CONFIG

    severity: Literal["high", "medium", "low"]
    confidence: int = Field(..., ge=80, le=100)
    location: str = Field(..., min_length=1)
    issue: str = Field(..., min_length=1)
    suggestion: str = Field(..., min_length=1)
