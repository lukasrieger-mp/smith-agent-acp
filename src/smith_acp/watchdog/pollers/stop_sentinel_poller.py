"""StopSentinelPoller — watches .smith/STOP marker, emits transitions."""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from smith_acp.state.notification import Notification
from smith_acp.state.notification_payload import (
    StopLiftedPayload,
    StopRequestedPayload,
)
from smith_acp.watchdog.pollers.notification_sink import NotificationSink
from smith_acp.watchdog.pollers.stop_file_watcher import StopFileWatcher


class StopSentinelPoller:
    """Watches the stop marker; emits stop.requested / stop.lifted on transitions."""

    def __init__(
        self,
        *,
        watcher: StopFileWatcher,
        sink: NotificationSink,
        interval_seconds: int = 2,
    ) -> None:
        self._watcher = watcher
        self._sink = sink
        self._interval = interval_seconds
        self._last_present: bool | None = None  # None = first cycle, no transition yet

    async def run_one_cycle(self) -> None:
        present = await self._watcher.is_present()
        if self._last_present is None:
            self._last_present = present
            # If the file is already present on startup, emit stop.requested
            # so the daemon enters stopped state.
            if present:
                await self._sink.emit(Notification(
                    received_at=datetime.now(UTC),
                    payload=StopRequestedPayload(kind="stop.requested"),
                ))
            return
        if present and not self._last_present:
            await self._sink.emit(Notification(
                received_at=datetime.now(UTC),
                payload=StopRequestedPayload(kind="stop.requested"),
            ))
        elif not present and self._last_present:
            await self._sink.emit(Notification(
                received_at=datetime.now(UTC),
                payload=StopLiftedPayload(kind="stop.lifted"),
            ))
        self._last_present = present

    async def run(self, *, stop_event: asyncio.Event) -> None:
        while not stop_event.is_set():
            await self.run_one_cycle()
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=self._interval)
            except TimeoutError:
                continue
