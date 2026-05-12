"""ActiveSmithPair — one entry in the active-smiths roster."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ActiveSmithPair(BaseModel):
    """One entry in the active-smiths roster — a spawned worker pair."""
    model_config = ConfigDict(extra="forbid")

    smith_name: str = Field(..., min_length=1)
    role: Literal["impl", "fixer"]
    subject: str = Field(..., min_length=1)
    run_id: str = Field(..., min_length=1)
    started_at: datetime
    worker_socket: Path | None = None
