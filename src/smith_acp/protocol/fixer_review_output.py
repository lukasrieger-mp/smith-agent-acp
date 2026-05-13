"""FixerReviewOutput — Anderson's holistic verdict on Smith's PR-review session."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.protocol.thread_validation import ThreadValidation


class FixerReviewOutput(BaseModel):
    """Anderson's reply to a FixerReviewInput."""

    model_config = STRICT_CONFIG

    mode: Literal["fixer-review"]
    thread_validations: list[ThreadValidation] = Field(default_factory=lambda: [])
    overall_concerns: list[str] = Field(default_factory=lambda: [])
