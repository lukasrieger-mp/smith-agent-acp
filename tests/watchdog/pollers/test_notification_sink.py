"""Tests for NotificationSink + FakeNotificationSink."""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from smith_acp.state.notification import Notification
from smith_acp.state.notification_payload import StopRequestedPayload
from smith_acp.watchdog.pollers.notification_sink import (
    FakeNotificationSink,
    NotificationSink,
)


class TestFakeNotificationSink:
    @pytest.mark.asyncio
    async def test_records_emissions(self) -> None:
        sink = FakeNotificationSink()
        n = Notification(
            received_at=datetime.now(UTC),
            payload=StopRequestedPayload(kind="stop.requested"),
        )
        await sink.emit(n)
        assert sink.emitted == [n]

    def test_protocol_check(self) -> None:
        s: NotificationSink = FakeNotificationSink()
        assert s is not None
