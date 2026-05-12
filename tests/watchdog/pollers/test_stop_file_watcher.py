"""Tests for FakeStopFileWatcher."""
from __future__ import annotations

import pytest

from smith_acp.watchdog.pollers.stop_file_watcher import (
    FakeStopFileWatcher,
    StopFileWatcher,
)


class TestFakeStopFileWatcher:
    @pytest.mark.asyncio
    async def test_default_absent(self) -> None:
        w = FakeStopFileWatcher()
        assert await w.is_present() is False
        assert w.check_count == 1

    @pytest.mark.asyncio
    async def test_initial_present(self) -> None:
        w = FakeStopFileWatcher(present=True)
        assert await w.is_present() is True

    @pytest.mark.asyncio
    async def test_toggle(self) -> None:
        w = FakeStopFileWatcher(present=False)
        assert await w.is_present() is False
        w.set_present(True)
        assert await w.is_present() is True
        w.set_present(False)
        assert await w.is_present() is False

    def test_protocol_check(self) -> None:
        w: StopFileWatcher = FakeStopFileWatcher()
        assert w is not None
