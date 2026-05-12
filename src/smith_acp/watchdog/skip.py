"""Skip — decision: do nothing, log the reason."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Skip(BaseModel):
    """The dispatcher should do nothing — reason for the structured log."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: str = Field(..., min_length=1)
