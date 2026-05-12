"""Tests for MonitorCadence."""
from __future__ import annotations

from smith_acp.state import MonitorCadence


class TestMonitorCadence:
    def test_defaults(self) -> None:
        c = MonitorCadence()
        assert c.quiet_cycles == 0
        assert c.interval_seconds == 60
        assert c.last_emit_at is None
