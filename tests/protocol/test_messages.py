"""Tests for typed ACP-domain message envelopes."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.protocol.messages import (
    DiffReviewInput,
    FixPrRoundInput,
    ImplementTicketInput,
    LogEntry,
    PlanReviewInput,
    SpecReviewInput,
    TriageInput,
)


class TestImplementTicketInput:
    def test_minimal_valid(self) -> None:
        msg = ImplementTicketInput(
            ticket_key="APP-1234",
            target_repo=Path("/repos/myapp"),
            branch="task/app-1234-foo",
            worktree=Path("/repos/myapp/.smith/worktrees/app-1234"),
        )
        assert msg.dry_run is False
        assert msg.confident is False

    def test_optional_flags(self) -> None:
        msg = ImplementTicketInput(
            ticket_key="APP-1234",
            target_repo=Path("/repos/myapp"),
            branch="task/app-1234-foo",
            worktree=Path("/repos/myapp/.smith/worktrees/app-1234"),
            dry_run=True,
            confident=True,
        )
        assert msg.dry_run is True
        assert msg.confident is True

    def test_missing_required_field_raises(self) -> None:
        with pytest.raises(ValidationError):
            ImplementTicketInput(   # type: ignore[call-arg]
                ticket_key="APP-1234",
            )

    def test_extra_field_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            ImplementTicketInput.model_validate({
                "ticket_key": "APP-1234",
                "target_repo": "/repos/myapp",
                "branch": "task/x",
                "worktree": "/repos/myapp/.smith/worktrees/x",
                "spurious_field": "nope",
            })


class TestFixPrRoundInput:
    def test_minimal_valid(self) -> None:
        msg = FixPrRoundInput(
            pr_number=891,
            branch="task/app-1234-foo",
            target_repo=Path("/repos/myapp"),
            worktree=Path("/repos/myapp/.smith/worktrees/app-1234"),
        )
        assert msg.dry_run is False

    def test_pr_number_must_be_positive(self) -> None:
        with pytest.raises(ValidationError):
            FixPrRoundInput(
                pr_number=0,
                branch="task/x",
                target_repo=Path("/repos/x"),
                worktree=Path("/repos/x/.smith/worktrees/y"),
            )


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


class TestReviewInputs:
    def test_spec_review_round_must_be_positive(self) -> None:
        msg = SpecReviewInput(
            mode="spec",
            artifact_path=Path("/repos/x/docs/spec.md"),
            target_repo=Path("/repos/x"),
            round=1,
        )
        assert msg.round == 1
        with pytest.raises(ValidationError):
            SpecReviewInput(
                mode="spec",
                artifact_path=Path("/repos/x/docs/spec.md"),
                target_repo=Path("/repos/x"),
                round=0,
            )

    def test_diff_review_requires_worktree(self) -> None:
        msg = DiffReviewInput(
            mode="diff",
            git_range="origin/develop...HEAD",
            target_repo=Path("/repos/x"),
            worktree=Path("/repos/x/.smith/worktrees/y"),
            round=1,
        )
        assert msg.git_range == "origin/develop...HEAD"

    def test_plan_review_distinct_from_spec(self) -> None:
        plan = PlanReviewInput(
            mode="plan",
            artifact_path=Path("/repos/x/docs/plan.md"),
            target_repo=Path("/repos/x"),
            round=1,
        )
        assert plan.mode == "plan"


class TestTriageInput:
    def test_basic(self) -> None:
        msg = TriageInput(
            mode="triage",
            thread_id="PRRT_abc123",
            finding_summary="Reviewer says null check is missing",
            proposed_action="dismiss-not-applicable",
            smith_reasoning="The cast happens after an explicit isNullOrEmpty check.",
            target_repo=Path("/repos/x"),
            worktree=Path("/repos/x/.smith/worktrees/y"),
        )
        assert msg.proposed_action == "dismiss-not-applicable"

    def test_invalid_action_rejected(self) -> None:
        with pytest.raises(ValidationError):
            TriageInput.model_validate({
                "mode": "triage",
                "thread_id": "PRRT_x",
                "finding_summary": "x",
                "proposed_action": "ignore",
                "smith_reasoning": "x",
                "target_repo": "/repos/x",
                "worktree": "/repos/x/wt",
            })
