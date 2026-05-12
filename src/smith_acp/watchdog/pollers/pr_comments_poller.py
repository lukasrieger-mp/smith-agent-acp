"""PrCommentsPoller — per-PR poller for unresolved review threads.

Emits pr.new_comments when the set of unresolved thread_ids grows.
Cadence adjusts via compute_next_interval — fast (60s) when active,
slowing through 300s and 1800s as quiet cycles accumulate.
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from smith_acp.state.notification import Notification
from smith_acp.state.notification_payload import PrNewCommentsPayload
from smith_acp.watchdog.pollers.cadence import compute_next_interval
from smith_acp.watchdog.pollers.notification_sink import NotificationSink
from smith_acp.watchdog.pollers.pr_comments_fetcher import PrCommentsFetcher
from smith_acp.watchdog.pollers.stop_file_watcher import StopFileWatcher


class PrCommentsPoller:
    """One per PR. Polls for new unresolved threads."""

    def __init__(
        self,
        *,
        pr_number: int,
        fetcher: PrCommentsFetcher,
        sink: NotificationSink,
        kick_watcher: StopFileWatcher,
    ) -> None:
        self._pr_number = pr_number
        self._fetcher = fetcher
        self._sink = sink
        self._kick_watcher = kick_watcher
        self._known_thread_ids: frozenset[str] = frozenset()
        self._quiet_cycles = 0
        self._next_interval_seconds = 60

    @property
    def next_interval_seconds(self) -> int:
        """Current sleep target — for testability."""
        return self._next_interval_seconds

    async def run_one_cycle(self) -> bool:
        """One poll iteration. Returns True if a notification was emitted."""
        snapshot = await self._fetcher.fetch(pr_number=self._pr_number)
        current = frozenset(snapshot.unresolved_thread_ids)
        new_ids = current - self._known_thread_ids
        self._known_thread_ids = current

        emitted = False
        if new_ids:
            await self._sink.emit(Notification(
                received_at=datetime.now(UTC),
                payload=PrNewCommentsPayload(
                    kind="pr.new_comments",
                    pr_number=self._pr_number,
                    branch=snapshot.branch,
                    new_thread_ids=sorted(new_ids),
                ),
            ))
            emitted = True

        kick = await self._kick_watcher.is_present()
        update = compute_next_interval(
            kick_present=kick,
            just_emitted=emitted,
            quiet_cycles=self._quiet_cycles,
        )
        self._next_interval_seconds = update.next_interval_seconds
        self._quiet_cycles = update.next_quiet_cycles
        return emitted

    async def run(self, *, stop_event: asyncio.Event) -> None:
        """Long-lived loop. Returns when stop_event is set."""
        while not stop_event.is_set():
            await self.run_one_cycle()
            if self._next_interval_seconds == 0:
                continue
            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=self._next_interval_seconds,
                )
            except TimeoutError:
                continue
