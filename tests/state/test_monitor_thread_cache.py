"""Tests for MonitorThreadCache."""
from __future__ import annotations

from datetime import UTC, datetime

from smith_acp.state import MonitorThreadCache


class TestMonitorThreadCache:
    def test_basic(self) -> None:
        cache = MonitorThreadCache(
            pr_number=891,
            unresolved_thread_ids=["PRRT_a", "PRRT_b"],
            last_polled_at=datetime(2026, 5, 12, tzinfo=UTC),
        )
        assert len(cache.unresolved_thread_ids) == 2
