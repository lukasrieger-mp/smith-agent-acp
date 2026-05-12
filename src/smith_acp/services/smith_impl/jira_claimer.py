"""JiraClaimer — abstraction over JIRA claim (transition + add label).

Production (Phase 5.x): wraps the gh JIRA bridge or atlassian REST.
Tests inject FakeJiraClaimer.
"""
from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict


class ClaimOutcome(BaseModel):
    """Result of attempting to claim a JIRA ticket."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    success: bool
    error_message: str | None = None


class JiraClaimer(Protocol):
    async def claim(self, *, ticket_key: str) -> ClaimOutcome: ...


class FakeJiraClaimer:
    """Test double. Defaults to success; can be configured to fail next call."""

    def __init__(self) -> None:
        self._next_failure: str | None = None
        self.calls: list[str] = []

    def fail_next(self, error_message: str) -> None:
        self._next_failure = error_message

    async def claim(self, *, ticket_key: str) -> ClaimOutcome:
        self.calls.append(ticket_key)
        if self._next_failure is not None:
            msg = self._next_failure
            self._next_failure = None
            return ClaimOutcome(success=False, error_message=msg)
        return ClaimOutcome(success=True)
