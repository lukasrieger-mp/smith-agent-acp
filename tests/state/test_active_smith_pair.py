"""Tests for ActiveSmithPair."""
from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from smith_acp.state import ActiveSmithPair


class TestActiveSmithPair:
    def test_basic(self) -> None:
        pair = ActiveSmithPair(
            smith_name="smith-impl-APP-1234",
            role="impl",
            subject="APP-1234",
            run_id="run_abc",
            started_at=datetime(2026, 5, 12, tzinfo=UTC),
        )
        assert pair.worker_socket is None

    def test_role_literal_enforced(self) -> None:
        with pytest.raises(ValidationError):
            ActiveSmithPair.model_validate({
                "smith_name": "x",
                "role": "ticket",   # legacy v1 value; rejected
                "subject": "x",
                "run_id": "x",
                "started_at": "2026-05-12T00:00:00Z",
            })
