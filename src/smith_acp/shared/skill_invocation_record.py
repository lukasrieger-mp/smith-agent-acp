"""SkillInvocationRecord — captured details of one skill invocation."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict


class SkillInvocationRecord(BaseModel):
    """Captured details of one skill invocation, for test assertions."""
    model_config = ConfigDict(frozen=True)

    name: str
    input: dict[str, Any]
