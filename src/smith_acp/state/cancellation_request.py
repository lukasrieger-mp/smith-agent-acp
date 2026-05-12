"""CancellationRequest — operator-issued abort request, persisted to disk."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CancellationRequest(BaseModel):
    """One pending cancellation request for a subject (ticket or PR)."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    subject: str = Field(..., min_length=1)
    requested_at: datetime
    reason: str | None = None
