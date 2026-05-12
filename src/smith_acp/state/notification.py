"""Notification — append-only typed log entry."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Notification(BaseModel):
    """Append-only typed log of notifications the daemon received/emitted."""
    model_config = ConfigDict(extra="forbid")

    type: Literal[
        "jira.new_candidates",
        "pr.new_comments",
        "stop.requested",
        "stop.lifted",
    ]
    received_at: datetime
    payload: dict[str, Any] = Field(default_factory=lambda: {})
