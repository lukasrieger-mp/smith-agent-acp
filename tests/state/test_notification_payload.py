"""Tests for NotificationPayload discriminated union."""
from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from smith_acp.state.notification import Notification
from smith_acp.state.notification_payload import (
    JiraNewCandidatesPayload,
    PrNewCommentsPayload,
    StopLiftedPayload,
    StopRequestedPayload,
)


class TestPayloadShapes:
    def test_jira_payload(self) -> None:
        p = JiraNewCandidatesPayload(kind="jira.new_candidates", candidate_keys=["APP-1"])
        assert p.kind == "jira.new_candidates"

    def test_pr_payload(self) -> None:
        p = PrNewCommentsPayload(
            kind="pr.new_comments",
            pr_number=891,
            branch="task/x",
            new_thread_ids=["PRRT_x"],
        )
        assert p.pr_number == 891

    def test_stop_requested_payload(self) -> None:
        p = StopRequestedPayload(kind="stop.requested")
        assert p.kind == "stop.requested"

    def test_stop_lifted_payload(self) -> None:
        p = StopLiftedPayload(kind="stop.lifted")
        assert p.kind == "stop.lifted"


class TestNotificationWithDiscriminator:
    def test_round_trip_jira(self) -> None:
        n = Notification(
            received_at=datetime.now(UTC),
            payload=JiraNewCandidatesPayload(
                kind="jira.new_candidates", candidate_keys=["APP-1"],
            ),
        )
        as_json = n.model_dump_json()
        decoded = Notification.model_validate_json(as_json)
        assert isinstance(decoded.payload, JiraNewCandidatesPayload)
        assert decoded.payload.candidate_keys == ["APP-1"]

    def test_round_trip_pr(self) -> None:
        n = Notification(
            received_at=datetime.now(UTC),
            payload=PrNewCommentsPayload(
                kind="pr.new_comments",
                pr_number=42, branch="b",
                new_thread_ids=["PRRT_a"],
            ),
        )
        decoded = Notification.model_validate_json(n.model_dump_json())
        assert isinstance(decoded.payload, PrNewCommentsPayload)

    def test_round_trip_stop_requested(self) -> None:
        n = Notification(
            received_at=datetime.now(UTC),
            payload=StopRequestedPayload(kind="stop.requested"),
        )
        decoded = Notification.model_validate_json(n.model_dump_json())
        assert isinstance(decoded.payload, StopRequestedPayload)

    def test_invalid_discriminator_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Notification.model_validate({
                "received_at": datetime.now(UTC).isoformat(),
                "payload": {"kind": "not-a-real-kind"},
            })
