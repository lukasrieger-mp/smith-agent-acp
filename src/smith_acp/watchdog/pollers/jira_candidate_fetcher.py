"""JiraCandidateFetcher — abstraction over fetching JIRA candidates.

Production (Phase 6.x): wraps gh JIRA bridge or atlassian REST to query
tickets in `jira_eligible_status` for the project. Tests use FakeJiraCandidateFetcher.
"""
from __future__ import annotations

from typing import Protocol


class JiraCandidateFetcher(Protocol):
    async def fetch(self) -> list[str]: ...


class FakeJiraCandidateFetcher:
    """Test double. Pre-register sequences of candidate lists; pops one per call."""

    def __init__(self, script: list[list[str]] | None = None) -> None:
        self._script: list[list[str]] = list(script or [])
        self.fetch_count = 0

    def enqueue(self, candidates: list[str]) -> None:
        self._script.append(list(candidates))

    async def fetch(self) -> list[str]:
        self.fetch_count += 1
        if not self._script:
            return []
        return self._script.pop(0)
