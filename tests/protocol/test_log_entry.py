"""Tests for LogEntry."""
from __future__ import annotations

from smith_acp.protocol import LogEntry


class TestLogEntry:
    def test_basic(self) -> None:
        from datetime import UTC, datetime
        entry = LogEntry(
            timestamp=datetime(2026, 5, 12, 12, 0, tzinfo=UTC),
            event="gate.spec.pass",
            details={"rounds": 1, "high_findings": 0},
        )
        assert entry.event == "gate.spec.pass"
        roundtripped = LogEntry.model_validate_json(entry.model_dump_json())
        assert roundtripped == entry
