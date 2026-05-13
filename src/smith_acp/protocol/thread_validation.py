"""ThreadValidation — Anderson's verdict on one of Smith's thread decisions."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class ThreadValidation(BaseModel):
    """Anderson's verdict on one ThreadOutcome from Smith."""

    model_config = STRICT_CONFIG

    thread_id: str = Field(..., min_length=1)
    decision: Literal[
        "agree-fix",
        "agree-dismiss",
        "disagree-must-fix",
        "escalate",
    ]
    reason: str = Field(..., min_length=1)
