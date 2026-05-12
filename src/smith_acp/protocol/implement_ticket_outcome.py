"""ImplementTicketOutcome — smith-impl's final outcome."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.protocol.log_entry import LogEntry


class ImplementTicketOutcome(BaseModel):
    """Smith-impl's final outcome."""
    model_config = STRICT_CONFIG

    result: Literal["success", "stuck", "error"]
    reason: str | None = None
    pr_url: str | None = None
    log_entries: list[LogEntry] = Field(default_factory=lambda: [])
