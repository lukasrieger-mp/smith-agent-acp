"""JiraCandidateFetcher — abstraction over fetching JIRA candidates.

Production (AcliJiraCandidateFetcher): JQL search via `acli jira workitem
search`. Tests use FakeJiraCandidateFetcher.
"""
from __future__ import annotations

import json
from typing import Protocol

from smith_acp.shared.acli import run_acli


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


class AcliJiraCandidateFetcher:
    """Production JiraCandidateFetcher — JQL search via `acli`.

    JQL convention (matches the previous smith-agent repo's jira_scan.sh):

        assignee = currentUser()
          AND status = "<eligible_status>"
          AND sprint in openSprints()
          AND "Story Points" <= <max_story_points>
          AND labels not in (auto-impl-failed, smith-implementing, no-auto-impl)
          AND project = <project_key>
        ORDER BY priority DESC, created ASC
    """

    _DEFAULT_EXCLUDED_LABELS: tuple[str, ...] = (
        "auto-impl-failed", "smith-implementing", "no-auto-impl",
    )

    def __init__(
        self,
        *,
        project_key: str,
        eligible_status: str,
        max_story_points: int,
        excluded_labels: tuple[str, ...] = _DEFAULT_EXCLUDED_LABELS,
    ) -> None:
        self._project_key = project_key
        self._eligible_status = eligible_status
        self._max_story_points = max_story_points
        self._excluded_labels = excluded_labels

    async def fetch(self) -> list[str]:
        jql = self._build_jql()
        rc, stdout, stderr = await run_acli(
            "jira", "workitem", "search",
            "--jql", jql,
            "--fields", "summary,priority",
            "--json",
        )
        if rc != 0:
            raise RuntimeError(
                f"acli search failed (exit {rc}): {stderr.strip()[:500]}"
            )
        items = json.loads(stdout)
        return [str(item["key"]) for item in items]

    def _build_jql(self) -> str:
        excluded = ", ".join(self._excluded_labels)
        return (
            f'assignee = currentUser() '
            f'AND status = "{self._eligible_status}" '
            f'AND sprint in openSprints() '
            f'AND "Story Points" <= {self._max_story_points} '
            f'AND labels not in ({excluded}) '
            f'AND project = {self._project_key} '
            f'ORDER BY priority DESC, created ASC'
        )
