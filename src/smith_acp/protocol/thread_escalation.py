"""ThreadEscalation — a PR review thread anderson escalated to human review."""
from __future__ import annotations

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class ThreadEscalation(BaseModel):
    """A thread Anderson escalated to human review during a fixer round."""
    model_config = STRICT_CONFIG

    thread_id: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1)
