"""Tests for AcliJiraCandidateFetcher."""
from __future__ import annotations

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.watchdog.pollers.jira_candidate_fetcher import (
    AcliJiraCandidateFetcher,
)


def _fetcher() -> AcliJiraCandidateFetcher:
    return AcliJiraCandidateFetcher(
        project_key="APP",
        eligible_status="Ready for Development",
        max_story_points=2,
    )


_DEFAULT_JQL = (
    'assignee = currentUser() '
    'AND status = "Ready for Development" '
    'AND sprint in openSprints() '
    'AND "Story Points" <= 2 '
    'AND labels not in (auto-impl-failed, smith-implementing, no-auto-impl) '
    'AND project = APP '
    'ORDER BY priority DESC, created ASC'
)


class TestAcliJiraCandidateFetcher:
    @pytest.mark.asyncio
    async def test_returns_keys_from_search_payload(
        self, fp: FakeProcess,
    ) -> None:
        fp.register(
            ["acli", "jira", "workitem", "search",
             "--jql", _DEFAULT_JQL,
             "--fields", "summary,priority", "--json"],
            stdout='[{"key": "APP-1"}, {"key": "APP-2"}]',
            returncode=0,
        )
        result = await _fetcher().fetch()
        assert result == ["APP-1", "APP-2"]

    @pytest.mark.asyncio
    async def test_empty_results(self, fp: FakeProcess) -> None:
        fp.register(
            ["acli", "jira", "workitem", "search",
             "--jql", _DEFAULT_JQL,
             "--fields", "summary,priority", "--json"],
            stdout='[]',
            returncode=0,
        )
        result = await _fetcher().fetch()
        assert result == []

    @pytest.mark.asyncio
    async def test_non_zero_exit_raises(self, fp: FakeProcess) -> None:
        fp.register(
            ["acli", "jira", "workitem", "search",
             "--jql", _DEFAULT_JQL,
             "--fields", "summary,priority", "--json"],
            stderr="Bad JQL",
            returncode=2,
        )
        with pytest.raises(RuntimeError, match="acli search failed"):
            await _fetcher().fetch()

    @pytest.mark.asyncio
    async def test_max_story_points_flows_into_jql(
        self, fp: FakeProcess,
    ) -> None:
        fetcher = AcliJiraCandidateFetcher(
            project_key="APP",
            eligible_status="Ready for Development",
            max_story_points=5,
        )
        expected_jql = (
            'assignee = currentUser() '
            'AND status = "Ready for Development" '
            'AND sprint in openSprints() '
            'AND "Story Points" <= 5 '
            'AND labels not in (auto-impl-failed, smith-implementing, no-auto-impl) '
            'AND project = APP '
            'ORDER BY priority DESC, created ASC'
        )
        fp.register(
            ["acli", "jira", "workitem", "search",
             "--jql", expected_jql,
             "--fields", "summary,priority", "--json"],
            stdout='[]',
            returncode=0,
        )
        await fetcher.fetch()

    @pytest.mark.asyncio
    async def test_custom_excluded_labels_flow_into_jql(
        self, fp: FakeProcess,
    ) -> None:
        fetcher = AcliJiraCandidateFetcher(
            project_key="APP",
            eligible_status="Ready for Development",
            max_story_points=2,
            excluded_labels=("foo", "bar"),
        )
        expected_jql = (
            'assignee = currentUser() '
            'AND status = "Ready for Development" '
            'AND sprint in openSprints() '
            'AND "Story Points" <= 2 '
            'AND labels not in (foo, bar) '
            'AND project = APP '
            'ORDER BY priority DESC, created ASC'
        )
        fp.register(
            ["acli", "jira", "workitem", "search",
             "--jql", expected_jql,
             "--fields", "summary,priority", "--json"],
            stdout='[]',
            returncode=0,
        )
        await fetcher.fetch()
