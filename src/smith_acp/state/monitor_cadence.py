"""MonitorCadence — current cadence state of the pr-comments monitor."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MonitorCadence(BaseModel):
    """Current cadence state of the pr-comments monitor."""
    model_config = ConfigDict(extra="forbid")

    quiet_cycles: int = Field(default=0, ge=0)
    interval_seconds: int = Field(default=60, ge=1)
    last_emit_at: datetime | None = None
