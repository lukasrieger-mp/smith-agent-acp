"""Tests for StopSentinelPoller."""
from __future__ import annotations

import pytest

from smith_acp.state.notification_payload import (
    StopLiftedPayload,
    StopRequestedPayload,
)
from smith_acp.watchdog.pollers.notification_sink import FakeNotificationSink
from smith_acp.watchdog.pollers.stop_file_watcher import FakeStopFileWatcher
from smith_acp.watchdog.pollers.stop_sentinel_poller import StopSentinelPoller


class TestStopSentinelPoller:
    @pytest.mark.asyncio
    async def test_no_emit_when_initially_absent(self) -> None:
        watcher = FakeStopFileWatcher(present=False)
        sink = FakeNotificationSink()
        poller = StopSentinelPoller(watcher=watcher, sink=sink)
        await poller.run_one_cycle()
        assert sink.emitted == []

    @pytest.mark.asyncio
    async def test_initial_present_emits_stop_requested(self) -> None:
        watcher = FakeStopFileWatcher(present=True)
        sink = FakeNotificationSink()
        poller = StopSentinelPoller(watcher=watcher, sink=sink)
        await poller.run_one_cycle()
        assert len(sink.emitted) == 1
        assert isinstance(sink.emitted[0].payload, StopRequestedPayload)

    @pytest.mark.asyncio
    async def test_absent_to_present_emits_stop_requested(self) -> None:
        watcher = FakeStopFileWatcher(present=False)
        sink = FakeNotificationSink()
        poller = StopSentinelPoller(watcher=watcher, sink=sink)
        await poller.run_one_cycle()
        watcher.set_present(True)
        await poller.run_one_cycle()
        assert len(sink.emitted) == 1
        assert isinstance(sink.emitted[0].payload, StopRequestedPayload)

    @pytest.mark.asyncio
    async def test_present_to_absent_emits_stop_lifted(self) -> None:
        watcher = FakeStopFileWatcher(present=True)
        sink = FakeNotificationSink()
        poller = StopSentinelPoller(watcher=watcher, sink=sink)
        await poller.run_one_cycle()   # initial: stop.requested
        watcher.set_present(False)
        await poller.run_one_cycle()
        assert len(sink.emitted) == 2
        assert isinstance(sink.emitted[0].payload, StopRequestedPayload)
        assert isinstance(sink.emitted[1].payload, StopLiftedPayload)

    @pytest.mark.asyncio
    async def test_no_emit_on_steady_state(self) -> None:
        watcher = FakeStopFileWatcher(present=False)
        sink = FakeNotificationSink()
        poller = StopSentinelPoller(watcher=watcher, sink=sink)
        for _ in range(5):
            await poller.run_one_cycle()
        assert sink.emitted == []
