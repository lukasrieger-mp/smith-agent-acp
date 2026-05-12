"""Dispatch — decision: spawn a worker."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from smith_acp.protocol import FixPrRoundInput, ImplementTicketInput


class Dispatch(BaseModel):
    """The dispatcher should spawn a worker with this input."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    role: Literal["impl", "fixer"]
    subject: str = Field(..., min_length=1)
    smith_name: str = Field(..., min_length=1)
    worker_input: ImplementTicketInput | FixPrRoundInput
