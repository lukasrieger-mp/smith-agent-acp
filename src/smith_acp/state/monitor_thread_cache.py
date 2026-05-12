"""MonitorThreadCache — pr-comments monitor's last-known thread list for one PR."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MonitorThreadCache(BaseModel):
    """The pr-comments monitor's last-known thread list for one PR.

    Used to compute diffs between polls — what threads are NEW.
    """
    model_config = ConfigDict(extra="forbid")

    pr_number: int = Field(..., gt=0)
    unresolved_thread_ids: list[str] = Field(default_factory=lambda: [])
    last_polled_at: datetime
