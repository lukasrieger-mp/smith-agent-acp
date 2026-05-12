"""Tests for Notification."""
from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from smith_acp.state import Notification


class TestNotification:
    def test_jira_candidates(self) -> None:
        n = Notification(
            type="jira.new_candidates",
            received_at=datetime(2026, 5, 12, tzinfo=UTC),
            payload={"keys": ["APP-1", "APP-2"]},
        )
        assert n.type == "jira.new_candidates"

    def test_invalid_type_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Notification.model_validate({
                "type": "not.a.real.type",
                "received_at": "2026-05-12T00:00:00Z",
                "payload": {},
            })
