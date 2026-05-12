"""LlmCallRecord — captured details of one LlmClient.call() invocation."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class LlmCallRecord(BaseModel):
    """Captured details of one LlmClient.call() invocation, for test assertions."""
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    system: str
    user: str
    output_type_name: str
