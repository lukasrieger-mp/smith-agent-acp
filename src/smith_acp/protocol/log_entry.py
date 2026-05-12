"""LogEntry — a structured log entry carried in worker outcomes."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class LogEntry(BaseModel):
    """A single structured log entry emitted by a worker, carried in outcomes."""
    model_config = STRICT_CONFIG

    timestamp: datetime
    event: str = Field(..., min_length=1)
    details: dict[str, Any] = Field(default_factory=dict)
