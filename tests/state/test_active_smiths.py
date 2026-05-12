"""Tests for ActiveSmiths roster."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

import pytest

from smith_acp.state import ActiveSmithPair, ActiveSmiths


def _pair(name: str, role: Literal["impl", "fixer"], subject: str) -> ActiveSmithPair:
    return ActiveSmithPair(
        smith_name=name,
        role=role,
        subject=subject,
        run_id=f"run_{name}",
        started_at=datetime(2026, 5, 12, tzinfo=UTC),
    )


class TestActiveSmiths:
    def test_count_empty(self) -> None:
        state = ActiveSmiths()
        assert state.count() == 0
        assert state.count(role="impl") == 0
        assert state.count(role="fixer") == 0

    def test_count_by_role(self) -> None:
        state = ActiveSmiths()
        state.add(_pair("smith-impl-APP-1", "impl", "APP-1"))
        state.add(_pair("smith-impl-APP-2", "impl", "APP-2"))
        state.add(_pair("smith-fixer-pr-100", "fixer", "100"))
        assert state.count() == 3
        assert state.count(role="impl") == 2
        assert state.count(role="fixer") == 1

    def test_has_subject(self) -> None:
        state = ActiveSmiths()
        state.add(_pair("smith-impl-APP-1", "impl", "APP-1"))
        assert state.has_subject("APP-1") is True
        assert state.has_subject("APP-2") is False

    def test_add_duplicate_smith_name_raises(self) -> None:
        state = ActiveSmiths()
        state.add(_pair("smith-impl-APP-1", "impl", "APP-1"))
        with pytest.raises(ValueError, match="already active"):
            state.add(_pair("smith-impl-APP-1", "impl", "APP-1"))

    def test_remove_by_name(self) -> None:
        state = ActiveSmiths()
        state.add(_pair("smith-impl-APP-1", "impl", "APP-1"))
        state.add(_pair("smith-impl-APP-2", "impl", "APP-2"))
        state.remove_by_name("smith-impl-APP-1")
        assert state.count() == 1
        assert state.has_subject("APP-1") is False
        assert state.has_subject("APP-2") is True

    def test_remove_by_name_missing_is_noop(self) -> None:
        state = ActiveSmiths()
        state.remove_by_name("nonexistent")   # must not raise
        assert state.count() == 0

    def test_round_trip_json(self) -> None:
        state = ActiveSmiths()
        state.add(_pair("smith-impl-APP-1", "impl", "APP-1"))
        roundtripped = ActiveSmiths.model_validate_json(state.model_dump_json())
        assert roundtripped == state
