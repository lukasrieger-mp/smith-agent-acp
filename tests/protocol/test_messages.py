"""Tests for typed ACP-domain message envelopes."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.protocol.messages import (
    FixPrRoundInput,
    ImplementTicketInput,
    LogEntry,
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
