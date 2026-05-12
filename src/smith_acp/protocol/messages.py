"""Typed message envelopes used between the daemon and workers.

Every payload that crosses an ACP boundary is one of these models.
Pydantic validation at the protocol layer makes "the LLM should
return JSON matching this shape" enforceable as code — a malformed
envelope fails validation before any orchestration logic sees it.

Domain inputs live here. Domain outputs live in the same module (see
below) for cohesion — input/output schemas evolve together per agent.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

_STRICT_CONFIG = ConfigDict(extra="forbid")


# ─── Worker inputs ──────────────────────────────────────────────────────────

class ImplementTicketInput(BaseModel):
    """Input to the smith-impl worker — implement one JIRA ticket end-to-end."""
    model_config = _STRICT_CONFIG

    ticket_key: str = Field(..., min_length=1)
    target_repo: Path
    branch: str = Field(..., min_length=1)
    worktree: Path
    dry_run: bool = False
    confident: bool = False


class FixPrRoundInput(BaseModel):
    """Input to the smith-fixer worker — one round of PR review feedback."""
    model_config = _STRICT_CONFIG

    pr_number: int = Field(..., gt=0)
    branch: str = Field(..., min_length=1)
    target_repo: Path
    worktree: Path
    dry_run: bool = False


# ─── Shared types ───────────────────────────────────────────────────────────

class LogEntry(BaseModel):
    """A single structured log entry emitted by a worker, carried in outcomes."""
    model_config = _STRICT_CONFIG

    timestamp: datetime
    event: str = Field(..., min_length=1)
    details: dict[str, Any] = Field(default_factory=dict)
