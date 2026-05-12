"""Tests for PrFixRound."""
from __future__ import annotations

from datetime import UTC, datetime

from smith_acp.state import PrFixRound


class TestPrFixRound:
    def test_defaults(self) -> None:
        r = PrFixRound(
            pr_number=891,
            first_round_at=datetime(2026, 5, 12, tzinfo=UTC),
            last_round_at=datetime(2026, 5, 12, tzinfo=UTC),
        )
        assert r.rounds == 0
        assert r.fix_total == 0
        assert r.dismiss_total == 0
        assert r.augment_trigger_count == 0

    def test_round_trip(self) -> None:
        original = PrFixRound(
            pr_number=891,
            rounds=3,
            fix_total=4,
            dismiss_total=7,
            augment_trigger_count=4,
            first_round_at=datetime(2026, 5, 12, tzinfo=UTC),
            last_round_at=datetime(2026, 5, 12, 16, tzinfo=UTC),
        )
        roundtripped = PrFixRound.model_validate_json(original.model_dump_json())
        assert roundtripped == original
