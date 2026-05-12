"""Cross-poller integration smoke test.

Drives one cycle of each poller against a shared FakeNotificationSink
and verifies emissions are independent.
"""
from __future__ import annotations

import pytest

from smith_acp.watchdog.pollers import (
    FakeJiraCandidateFetcher,
    FakeNotificationSink,
    FakePrCommentsFetcher,
    FakeStopFileWatcher,
    JiraPoller,
    PrCommentsPoller,
    PrThreadsSnapshot,
    StopSentinelPoller,
)


class TestPollersIntegration:
    @pytest.mark.asyncio
    async def test_three_pollers_share_one_sink(self) -> None:
        sink = FakeNotificationSink()

        jira_fetcher = FakeJiraCandidateFetcher(script=[["APP-1"]])
        jira_poller = JiraPoller(
            fetcher=jira_fetcher, sink=sink, interval_seconds=60,
        )

        pr_fetcher = FakePrCommentsFetcher()
        pr_fetcher.enqueue(PrThreadsSnapshot(
            pr_number=891, branch="task/x", unresolved_thread_ids=["A"],
        ))
        pr_poller = PrCommentsPoller(
            pr_number=891,
            fetcher=pr_fetcher,
            sink=sink,
            kick_watcher=FakeStopFileWatcher(present=False),
        )

        stop_watcher = FakeStopFileWatcher(present=True)
        stop_poller = StopSentinelPoller(watcher=stop_watcher, sink=sink)

        await jira_poller.run_one_cycle()
        await pr_poller.run_one_cycle()
        await stop_poller.run_one_cycle()

        kinds = {n.payload.kind for n in sink.emitted}
        assert kinds == {
            "jira.new_candidates",
            "pr.new_comments",
            "stop.requested",
        }

    def test_public_api_imports(self) -> None:
        """All re-exports importable from the package."""
        from smith_acp.watchdog.pollers import (
            CadenceUpdate,
            JiraPoller,
            PrCommentsPoller,
            StopSentinelPoller,
            compute_next_interval,
        )
        assert callable(compute_next_interval)
        assert CadenceUpdate.__name__ == "CadenceUpdate"
        assert JiraPoller.__name__ == "JiraPoller"
        assert PrCommentsPoller.__name__ == "PrCommentsPoller"
        assert StopSentinelPoller.__name__ == "StopSentinelPoller"
