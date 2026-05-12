"""Tests for Notification."""
from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from smith_acp.state import Notification
from smith_acp.state.notification_payload import JiraNewCandidatesPayload


class TestNotification:
    def test_jira_candidates(self) -> None:
        n = Notification(
            received_at=datetime(2026, 5, 12, tzinfo=UTC),
            payload=JiraNewCandidatesPayload(
                kind="jira.new_candidates",
                candidate_keys=["APP-1", "APP-2"],
            ),
        )
        assert n.payload.kind == "jira.new_candidates"

    def test_invalid_payload_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Notification.model_validate({
                "received_at": "2026-05-12T00:00:00Z",
                "payload": {"kind": "not.a.real.type"},
            })
