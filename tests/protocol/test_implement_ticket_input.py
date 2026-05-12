"""Tests for ImplementTicketInput."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.protocol import ImplementTicketInput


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
