"""JiraPoller — periodically scans for new JIRA candidates."""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from smith_acp.state.notification import Notification
from smith_acp.state.notification_payload import JiraNewCandidatesPayload
from smith_acp.watchdog.pollers.jira_candidate_fetcher import JiraCandidateFetcher
from smith_acp.watchdog.pollers.notification_sink import NotificationSink


class JiraPoller:
    """Run an async loop that emits jira.new_candidates when the set changes."""

    def __init__(
        self,
        *,
        fetcher: JiraCandidateFetcher,
        sink: NotificationSink,
        interval_seconds: int,
    ) -> None:
        self._fetcher = fetcher
        self._sink = sink
        self._interval = interval_seconds
        self._last_seen: frozenset[str] = frozenset()

    async def run_one_cycle(self) -> None:
        """One poll iteration; exposed for testability."""
        current = frozenset(await self._fetcher.fetch())
        if current == self._last_seen:
            return
        self._last_seen = current
        if not current:
            return  # transition to empty isn't worth emitting
        await self._sink.emit(Notification(
            received_at=datetime.now(UTC),
            payload=JiraNewCandidatesPayload(
                kind="jira.new_candidates",
                candidate_keys=sorted(current),
            ),
        ))

    async def run(self, *, stop_event: asyncio.Event) -> None:
        """Long-lived async task. Returns when stop_event is set."""
        while not stop_event.is_set():
            await self.run_one_cycle()
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=self._interval)
            except TimeoutError:
                continue
