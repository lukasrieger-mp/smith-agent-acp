"""PrOpener — abstraction over `gh pr create`.

Production (Phase 5.x): subprocess `gh pr create --base main ...`.
Tests inject FakePrOpener.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict


class PrOpenOutcome(BaseModel):
    """Result of attempting to open a PR."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    success: bool
    pr_url: str | None = None
    error_message: str | None = None


class PrOpener(Protocol):
    async def open(
        self,
        *,
        ticket_key: str,
        branch: str,
        worktree: Path,
        spec_path: Path,
        plan_path: Path,
    ) -> PrOpenOutcome: ...


class FakePrOpener:
    """Test double. Defaults to a canned GitHub URL."""

    _DEFAULT_URL = "https://github.com/myorg/repo/pull/1"

    def __init__(self) -> None:
        self._next_url: str | None = None
        self._next_failure: str | None = None

    def next_url(self, url: str) -> None:
        self._next_url = url

    def fail_next(self, error_message: str) -> None:
        self._next_failure = error_message

    async def open(
        self,
        *,
        ticket_key: str,
        branch: str,
        worktree: Path,
        spec_path: Path,
        plan_path: Path,
    ) -> PrOpenOutcome:
        del ticket_key, branch, worktree, spec_path, plan_path
        if self._next_failure is not None:
            msg = self._next_failure
            self._next_failure = None
            return PrOpenOutcome(success=False, error_message=msg)
        url = self._next_url or self._DEFAULT_URL
        self._next_url = None
        return PrOpenOutcome(success=True, pr_url=url)
