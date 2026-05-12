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
from typing import Any, Literal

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


# ─── Anderson review-request inputs (discriminated union by `mode`) ─────────

class SpecReviewInput(BaseModel):
    """Anderson reviews a spec markdown file."""
    model_config = _STRICT_CONFIG

    mode: Literal["spec"]
    artifact_path: Path
    target_repo: Path
    round: int = Field(..., ge=1, le=3)


class PlanReviewInput(BaseModel):
    """Anderson reviews a plan markdown file."""
    model_config = _STRICT_CONFIG

    mode: Literal["plan"]
    artifact_path: Path
    target_repo: Path
    round: int = Field(..., ge=1, le=3)


class DiffReviewInput(BaseModel):
    """Anderson reviews a git diff range."""
    model_config = _STRICT_CONFIG

    mode: Literal["diff"]
    git_range: str = Field(..., min_length=1)
    target_repo: Path
    worktree: Path
    round: int = Field(..., ge=1, le=3)


class TriageInput(BaseModel):
    """Anderson validates Smith's per-finding dismissal proposal."""
    model_config = _STRICT_CONFIG

    mode: Literal["triage"]
    thread_id: str = Field(..., min_length=1)
    finding_summary: str = Field(..., min_length=1)
    proposed_action: Literal["dismiss-not-applicable", "dismiss-not-worth-it"]
    smith_reasoning: str = Field(..., min_length=1)
    target_repo: Path
    worktree: Path


AndersonInput = SpecReviewInput | PlanReviewInput | DiffReviewInput | TriageInput
"""Discriminated union the anderson agent dispatches on at run-start."""


# ─── Outputs ────────────────────────────────────────────────────────────────

class Finding(BaseModel):
    """A single review finding from anderson, post-confidence-filter."""
    model_config = _STRICT_CONFIG

    severity: Literal["high", "medium", "low"]
    confidence: int = Field(..., ge=80, le=100)
    location: str = Field(..., min_length=1)
    issue: str = Field(..., min_length=1)
    suggestion: str = Field(..., min_length=1)


class ReviewFindings(BaseModel):
    """Anderson's reply for spec/plan/diff modes."""
    model_config = _STRICT_CONFIG

    mode: Literal["review"]
    findings: list[Finding] = Field(default_factory=lambda: [])


class TriageDecision(BaseModel):
    """Anderson's reply for triage mode — validates a Smith dismissal proposal."""
    model_config = _STRICT_CONFIG

    mode: Literal["triage"]
    decision: Literal["drop", "hold", "escalate"]
    reason: str = Field(..., min_length=1)


AndersonOutput = ReviewFindings | TriageDecision


class ThreadEscalation(BaseModel):
    """A thread Anderson escalated to human review during a fixer round."""
    model_config = _STRICT_CONFIG

    thread_id: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1)


class ImplementTicketOutcome(BaseModel):
    """Smith-impl's final outcome."""
    model_config = _STRICT_CONFIG

    result: Literal["success", "stuck", "error"]
    reason: str | None = None
    pr_url: str | None = None
    log_entries: list[LogEntry] = Field(default_factory=lambda: [])


class FixerOutcome(BaseModel):
    """Smith-fixer's final outcome — one round."""
    model_config = _STRICT_CONFIG

    result: Literal["converged", "continuing", "stuck", "degenerate", "error"]
    reason: str | None = None
    fix_count: int = Field(default=0, ge=0)
    dismiss_count: int = Field(default=0, ge=0)
    escalations: list[ThreadEscalation] = Field(default_factory=lambda: [])
