"""FixerOutcome — smith-fixer's final outcome for one round."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.protocol.thread_escalation import ThreadEscalation


class FixerOutcome(BaseModel):
    """Smith-fixer's final outcome — one round."""
    model_config = STRICT_CONFIG

    result: Literal["converged", "continuing", "stuck", "degenerate", "error"]
    reason: str | None = None
    fix_count: int = Field(default=0, ge=0)
    dismiss_count: int = Field(default=0, ge=0)
    escalations: list[ThreadEscalation] = Field(default_factory=lambda: [])
