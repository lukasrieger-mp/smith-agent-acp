"""PrFixRound — per-PR fix-round counter."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PrFixRound(BaseModel):
    """Per-PR fix-round counter — drives the round-cap escalation policy."""
    model_config = ConfigDict(extra="forbid")

    pr_number: int = Field(..., gt=0)
    rounds: int = Field(default=0, ge=0)
    fix_total: int = Field(default=0, ge=0)
    dismiss_total: int = Field(default=0, ge=0)
    augment_trigger_count: int = Field(default=0, ge=0)
    first_round_at: datetime
    last_round_at: datetime
