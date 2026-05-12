"""NotificationSink — pollers emit typed notifications via this Protocol.

Production: wraps an asyncio.Queue the dispatcher reads from. Tests use
FakeNotificationSink which records emissions in-memory.
"""
from __future__ import annotations

from typing import Protocol

from smith_acp.state.notification import Notification


class NotificationSink(Protocol):
    """Where pollers publish their notifications."""

    async def emit(self, notification: Notification) -> None: ...


class FakeNotificationSink:
    """Test double. Records every emit so tests can assert on the sequence."""

    def __init__(self) -> None:
        self.emitted: list[Notification] = []

    async def emit(self, notification: Notification) -> None:
        self.emitted.append(notification)
