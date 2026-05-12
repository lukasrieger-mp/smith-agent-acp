"""TriageDecision — anderson's reply for triage mode."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class TriageDecision(BaseModel):
    """Anderson's reply for triage mode — validates a Smith dismissal proposal."""
    model_config = STRICT_CONFIG

    mode: Literal["triage"]
    decision: Literal["drop", "hold", "escalate"]
    reason: str = Field(..., min_length=1)
