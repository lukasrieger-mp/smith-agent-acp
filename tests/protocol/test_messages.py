"""Tests for typed ACP-domain message envelopes."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.protocol.messages import (
    DiffReviewInput,
    Finding,
    FixerOutcome,
    FixPrRoundInput,
    ImplementTicketInput,
    ImplementTicketOutcome,
    LogEntry,
    PlanReviewInput,
    ReviewFindings,
    SpecReviewInput,
    ThreadEscalation,
    TriageDecision,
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


class TestFinding:
    def test_valid_high_confidence(self) -> None:
        f = Finding(
            severity="high",
            confidence=85,
            location="src/foo.kt:42",
            issue="NPE when upstream returns empty Optional",
            suggestion="Use Optional.orElseThrow with explicit message",
        )
        assert f.confidence == 85

    def test_confidence_must_be_80_or_above(self) -> None:
        with pytest.raises(ValidationError):
            Finding(
                severity="low",
                confidence=70,
                location="x:1",
                issue="x",
                suggestion="x",
            )


class TestReviewFindings:
    def test_empty_findings_is_valid(self) -> None:
        result = ReviewFindings(mode="review", findings=[])
        assert result.findings == []

    def test_multiple_findings(self) -> None:
        result = ReviewFindings(
            mode="review",
            findings=[
                Finding(
                    severity="high", confidence=90, location="a:1", issue="x", suggestion="y",
                ),
                Finding(
                    severity="medium", confidence=85, location="b:2", issue="x", suggestion="y",
                ),
            ],
        )
        assert len(result.findings) == 2


class TestTriageDecision:
    def test_drop(self) -> None:
        d = TriageDecision(
            mode="triage", decision="drop", reason="Smith's read of the code is correct",
        )
        assert d.decision == "drop"

    def test_invalid_decision_rejected(self) -> None:
        with pytest.raises(ValidationError):
            TriageDecision.model_validate({
                "mode": "triage",
                "decision": "maybe",
                "reason": "x",
            })


class TestImplementTicketOutcome:
    def test_success(self) -> None:
        outcome = ImplementTicketOutcome(
            result="success",
            pr_url="https://github.com/x/y/pull/1",
            log_entries=[],
        )
        assert outcome.result == "success"
        assert outcome.reason is None

    def test_stuck_with_reason(self) -> None:
        outcome = ImplementTicketOutcome(
            result="stuck",
            reason="spec gate not converging after 3 rounds",
            log_entries=[],
        )
        assert outcome.reason == "spec gate not converging after 3 rounds"


class TestFixerOutcome:
    def test_converged_with_counts(self) -> None:
        outcome = FixerOutcome(
            result="converged",
            fix_count=0,
            dismiss_count=3,
        )
        assert outcome.escalations == []

    def test_with_escalations(self) -> None:
        outcome = FixerOutcome(
            result="continuing",
            fix_count=2,
            dismiss_count=1,
            escalations=[
                ThreadEscalation(thread_id="PRRT_x", reason="needs cross-team input"),
            ],
        )
        assert len(outcome.escalations) == 1
