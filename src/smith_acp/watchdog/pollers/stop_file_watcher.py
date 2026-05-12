"""StopFileWatcher — abstraction over checking the .smith/STOP marker.

Production (Phase 6.x): wraps `Path.exists()` on the configured stop path.
Tests use FakeStopFileWatcher which drives presence transitions.
"""
from __future__ import annotations

from typing import Protocol


class StopFileWatcher(Protocol):
    async def is_present(self) -> bool: ...


class FakeStopFileWatcher:
    """Test double. Toggle presence directly; pollers see what you set."""

    def __init__(self, present: bool = False) -> None:
        self._present = present
        self.check_count = 0

    def set_present(self, present: bool) -> None:
        self._present = present

    async def is_present(self) -> bool:
        self.check_count += 1
        return self._present
