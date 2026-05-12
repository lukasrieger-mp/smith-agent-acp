"""Tests for FixPrRoundInput."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.protocol import FixPrRoundInput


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
