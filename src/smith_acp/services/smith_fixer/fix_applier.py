"""FixApplier — abstraction over how smith-fixer applies a code edit.

Production (Phase 4.x): wraps claude-agent-sdk to make the actual edit,
then runs quality-check.sh via subprocess. Tests inject FakeFixApplier
with pre-registered outcomes per thread_id.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from smith_acp.services.smith_fixer.review_thread import ReviewThread


class FixOutcome(BaseModel):
    """The result of attempting to apply a fix to one thread."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    success: bool
    quality_check_passed: bool
    error_message: str | None = None


class FixApplier(Protocol):
    """Apply a code edit + run quality check for one finding."""

    async def apply(
        self,
        *,
        thread: ReviewThread,
        worktree: Path,
    ) -> FixOutcome: ...


class FakeFixApplier:
    """Test double. Pre-register outcomes per thread_id; defaults to success."""

    def __init__(self) -> None:
        self._outcomes: dict[str, FixOutcome] = {}

    def register_outcome(self, *, thread_id: str, outcome: FixOutcome) -> None:
        self._outcomes[thread_id] = outcome

    async def apply(
        self,
        *,
        thread: ReviewThread,
        worktree: Path,  # accepted for Protocol parity, unused in fake
    ) -> FixOutcome:
        if thread.thread_id in self._outcomes:
            return self._outcomes[thread.thread_id]
        return FixOutcome(success=True, quality_check_passed=True)
