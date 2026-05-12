"""ReviewFindings — anderson's reply for spec/plan/diff modes."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.protocol.finding import Finding


class ReviewFindings(BaseModel):
    """Anderson's reply for spec/plan/diff modes."""
    model_config = STRICT_CONFIG

    mode: Literal["review"]
    findings: list[Finding] = Field(default_factory=lambda: [])
