"""PrReviewReport — Smith's holistic report after reviewing all PR threads."""
from __future__ import annotations

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.protocol.thread_outcome import ThreadOutcome


class PrReviewReport(BaseModel):
    """Smith's full report from one PR-review session."""

    model_config = STRICT_CONFIG

    thread_outcomes: list[ThreadOutcome] = Field(default_factory=lambda: [])
    files_edited: list[str] = Field(default_factory=lambda: [])
    summary: str = Field(default="")
