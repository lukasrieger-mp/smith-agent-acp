"""GitPusher — abstraction over `git push`.

Production (Phase 4.x): subprocess `git push`. Tests inject FakeGitPusher.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict


class PushOutcome(BaseModel):
    """Result of attempting to push the branch."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    success: bool
    commits_pushed: int = 0
    error_message: str | None = None


class GitPusher(Protocol):
    async def push(self, *, worktree: Path, branch: str) -> PushOutcome: ...


class _PushCall(BaseModel):
    model_config = ConfigDict(frozen=True)
    worktree: Path
    branch: str


class FakeGitPusher:
    """Test double. Defaults to success; can be configured to fail next call."""

    def __init__(self) -> None:
        self._next_failure: str | None = None
        self.calls: list[_PushCall] = []

    def fail_next(self, error_message: str) -> None:
        """The next .push() will return PushOutcome(success=False, ...)."""
        self._next_failure = error_message

    async def push(self, *, worktree: Path, branch: str) -> PushOutcome:
        self.calls.append(_PushCall(worktree=worktree, branch=branch))
        if self._next_failure is not None:
            msg = self._next_failure
            self._next_failure = None
            return PushOutcome(success=False, error_message=msg)
        return PushOutcome(success=True, commits_pushed=1)
