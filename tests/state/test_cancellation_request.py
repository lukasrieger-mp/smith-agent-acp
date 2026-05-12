"""Tests for CancellationRequest."""
from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from smith_acp.state import CancellationRequest


class TestCancellationRequest:
    def test_basic(self) -> None:
        c = CancellationRequest(
            subject="APP-1234",
            requested_at=datetime(2026, 5, 12, tzinfo=UTC),
        )
        assert c.subject == "APP-1234"
        assert c.reason is None

    def test_with_reason(self) -> None:
        c = CancellationRequest(
            subject="891",
            requested_at=datetime.now(UTC),
            reason="operator override",
        )
        assert c.reason == "operator override"

    def test_empty_subject_rejected(self) -> None:
        with pytest.raises(ValidationError):
            CancellationRequest(subject="", requested_at=datetime.now(UTC))

    def test_extra_field_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            CancellationRequest.model_validate({
                "subject": "x",
                "requested_at": "2026-05-12T00:00:00Z",
                "extra": "no",
            })
