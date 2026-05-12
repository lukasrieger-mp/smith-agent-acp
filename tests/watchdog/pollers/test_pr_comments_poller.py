"""Tests for PrCommentsPoller."""
from __future__ import annotations

import pytest

from smith_acp.state.notification_payload import PrNewCommentsPayload
from smith_acp.watchdog.pollers.notification_sink import FakeNotificationSink
from smith_acp.watchdog.pollers.pr_comments_fetcher import (
    FakePrCommentsFetcher,
    PrThreadsSnapshot,
)
from smith_acp.watchdog.pollers.pr_comments_poller import PrCommentsPoller
from smith_acp.watchdog.pollers.stop_file_watcher import FakeStopFileWatcher


def _make_poller(
    pr_number: int,
    fetcher: FakePrCommentsFetcher,
    sink: FakeNotificationSink,
    kick: FakeStopFileWatcher | None = None,
) -> PrCommentsPoller:
    return PrCommentsPoller(
        pr_number=pr_number,
        fetcher=fetcher,
        sink=sink,
        kick_watcher=kick or FakeStopFileWatcher(present=False),
    )


class TestPrCommentsPoller:
    @pytest.mark.asyncio
    async def test_emits_on_first_threads(self) -> None:
        fetcher = FakePrCommentsFetcher()
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=891, branch="task/x", unresolved_thread_ids=["A", "B"],
        ))
        sink = FakeNotificationSink()
        poller = _make_poller(891, fetcher, sink)

        emitted = await poller.run_one_cycle()
        assert emitted is True
        assert len(sink.emitted) == 1
        payload = sink.emitted[0].payload
        assert isinstance(payload, PrNewCommentsPayload)
        assert payload.pr_number == 891
        assert sorted(payload.new_thread_ids) == ["A", "B"]

    @pytest.mark.asyncio
    async def test_emits_only_diffs_on_grow(self) -> None:
        fetcher = FakePrCommentsFetcher()
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b", unresolved_thread_ids=["A"],
        ))
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b", unresolved_thread_ids=["A", "B"],
        ))
        sink = FakeNotificationSink()
        poller = _make_poller(1, fetcher, sink)

        await poller.run_one_cycle()
        await poller.run_one_cycle()
        assert len(sink.emitted) == 2
        payload2 = sink.emitted[1].payload
        assert isinstance(payload2, PrNewCommentsPayload)
        assert payload2.new_thread_ids == ["B"]   # only the new one

    @pytest.mark.asyncio
    async def test_no_emit_when_set_unchanged(self) -> None:
        fetcher = FakePrCommentsFetcher()
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b", unresolved_thread_ids=["A"],
        ))
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b", unresolved_thread_ids=["A"],
        ))
        sink = FakeNotificationSink()
        poller = _make_poller(1, fetcher, sink)

        await poller.run_one_cycle()
        await poller.run_one_cycle()
        assert len(sink.emitted) == 1

    @pytest.mark.asyncio
    async def test_no_emit_on_shrink(self) -> None:
        """Threads being resolved shouldn't trigger an emit."""
        fetcher = FakePrCommentsFetcher()
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b", unresolved_thread_ids=["A", "B"],
        ))
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b", unresolved_thread_ids=["A"],
        ))
        sink = FakeNotificationSink()
        poller = _make_poller(1, fetcher, sink)

        await poller.run_one_cycle()
        await poller.run_one_cycle()
        assert len(sink.emitted) == 1   # only the initial emit

    @pytest.mark.asyncio
    async def test_quiet_cycles_slow_cadence(self) -> None:
        fetcher = FakePrCommentsFetcher()
        sink = FakeNotificationSink()
        poller = _make_poller(1, fetcher, sink)

        # Four empty cycles → cadence should reach medium (300s)
        for _ in range(4):
            await poller.run_one_cycle()
        assert poller.next_interval_seconds == 300

    @pytest.mark.asyncio
    async def test_kick_forces_immediate(self) -> None:
        fetcher = FakePrCommentsFetcher()
        sink = FakeNotificationSink()
        kick = FakeStopFileWatcher(present=False)
        poller = _make_poller(1, fetcher, sink, kick)

        # accumulate quiet cycles
        for _ in range(5):
            await poller.run_one_cycle()
        assert poller.next_interval_seconds > 60

        # operator drops the kick file
        kick.set_present(True)
        await poller.run_one_cycle()
        assert poller.next_interval_seconds == 0
