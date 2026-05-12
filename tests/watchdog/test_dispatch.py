"""Tests for Dispatch decision."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.protocol import ImplementTicketInput
from smith_acp.watchdog import Dispatch


class TestDispatch:
    def test_basic_impl_dispatch(self) -> None:
        d = Dispatch(
            role="impl",
            subject="APP-1234",
            smith_name="smith-impl-APP-1234",
            worker_input=ImplementTicketInput(
                ticket_key="APP-1234",
                target_repo=Path("/repos/x"),
                branch="task/x",
                worktree=Path("/repos/x/.smith/worktrees/x"),
            ),
        )
        assert d.role == "impl"

    def test_role_literal_enforced(self) -> None:
        with pytest.raises(ValidationError):
            Dispatch.model_validate({
                "role": "bogus",
                "subject": "x",
                "smith_name": "x",
                "worker_input": {
                    "ticket_key": "x",
                    "target_repo": "/r",
                    "branch": "b",
                    "worktree": "/w",
                },
            })
