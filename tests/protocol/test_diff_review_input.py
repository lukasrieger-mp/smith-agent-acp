"""Tests for DiffReviewInput."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import DiffReviewInput


class TestDiffReviewInput:
    def test_requires_worktree(self) -> None:
        msg = DiffReviewInput(
            mode="diff",
            git_range="origin/develop...HEAD",
            target_repo=Path("/repos/x"),
            worktree=Path("/repos/x/.smith/worktrees/y"),
            round=1,
        )
        assert msg.git_range == "origin/develop...HEAD"
