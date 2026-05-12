"""Tests for JiraPoller."""
from __future__ import annotations

import pytest

from smith_acp.state.notification_payload import JiraNewCandidatesPayload
from smith_acp.watchdog.pollers.jira_candidate_fetcher import FakeJiraCandidateFetcher
from smith_acp.watchdog.pollers.jira_poller import JiraPoller
from smith_acp.watchdog.pollers.notification_sink import FakeNotificationSink


class TestJiraPoller:
    @pytest.mark.asyncio
    async def test_emits_on_new_candidates(self) -> None:
        fetcher = FakeJiraCandidateFetcher(script=[["APP-1"]])
        sink = FakeNotificationSink()
        poller = JiraPoller(fetcher=fetcher, sink=sink, interval_seconds=60)

        await poller.run_one_cycle()
        assert len(sink.emitted) == 1
        payload = sink.emitted[0].payload
        assert isinstance(payload, JiraNewCandidatesPayload)
        assert payload.candidate_keys == ["APP-1"]

    @pytest.mark.asyncio
    async def test_no_emit_when_unchanged(self) -> None:
        fetcher = FakeJiraCandidateFetcher(script=[["APP-1"], ["APP-1"]])
        sink = FakeNotificationSink()
        poller = JiraPoller(fetcher=fetcher, sink=sink, interval_seconds=60)

        await poller.run_one_cycle()
        await poller.run_one_cycle()
        assert len(sink.emitted) == 1   # second cycle: same set, no emit

    @pytest.mark.asyncio
    async def test_emits_again_when_set_grows(self) -> None:
        fetcher = FakeJiraCandidateFetcher(script=[["APP-1"], ["APP-1", "APP-2"]])
        sink = FakeNotificationSink()
        poller = JiraPoller(fetcher=fetcher, sink=sink, interval_seconds=60)

        await poller.run_one_cycle()
        await poller.run_one_cycle()
        assert len(sink.emitted) == 2

    @pytest.mark.asyncio
    async def test_no_emit_on_empty(self) -> None:
        fetcher = FakeJiraCandidateFetcher(script=[[]])
        sink = FakeNotificationSink()
        poller = JiraPoller(fetcher=fetcher, sink=sink, interval_seconds=60)

        await poller.run_one_cycle()
        assert sink.emitted == []
