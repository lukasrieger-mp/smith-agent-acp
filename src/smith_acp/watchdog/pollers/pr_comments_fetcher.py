"""PrCommentsFetcher — abstraction over fetching unresolved review threads.

Production (Phase 6.x): wraps `gh api graphql` for review thread queries.
Tests use FakePrCommentsFetcher.
"""
from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field


class PrThreadsSnapshot(BaseModel):
    """One snapshot of unresolved review threads on a PR."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    pr_number: int = Field(..., gt=0)
    branch: str = Field(..., min_length=1)
    unresolved_thread_ids: list[str] = Field(default_factory=lambda: [])


class PrCommentsFetcher(Protocol):
    async def fetch(self, *, pr_number: int) -> PrThreadsSnapshot: ...


class FakePrCommentsFetcher:
    """Test double. Pre-register snapshots per pr_number; pops one per call.

    If the script is exhausted for a pr_number, returns an empty snapshot
    (no unresolved threads).
    """

    def __init__(self) -> None:
        self._scripts: dict[int, list[PrThreadsSnapshot]] = {}
        self._default_branch: dict[int, str] = {}
        self.fetch_count = 0

    def enqueue(self, snapshot: PrThreadsSnapshot) -> None:
        self._scripts.setdefault(snapshot.pr_number, []).append(snapshot)
        self._default_branch.setdefault(snapshot.pr_number, snapshot.branch)

    async def fetch(self, *, pr_number: int) -> PrThreadsSnapshot:
        self.fetch_count += 1
        queue = self._scripts.get(pr_number)
        if queue:
            return queue.pop(0)
        branch = self._default_branch.get(pr_number, "main")
        return PrThreadsSnapshot(
            pr_number=pr_number,
            branch=branch,
            unresolved_thread_ids=[],
        )
