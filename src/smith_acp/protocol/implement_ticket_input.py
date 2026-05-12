"""ImplementTicketInput — input to the smith-impl worker."""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class ImplementTicketInput(BaseModel):
    """Input to the smith-impl worker — implement one JIRA ticket end-to-end."""
    model_config = STRICT_CONFIG

    ticket_key: str = Field(..., min_length=1)
    target_repo: Path
    branch: str = Field(..., min_length=1)
    worktree: Path
    dry_run: bool = False
    confident: bool = False
