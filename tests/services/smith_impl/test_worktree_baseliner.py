"""Tests for FakeWorktreeBaseliner."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.worktree_baseliner import (
    FakeWorktreeBaseliner,
    WorktreeBaseliner,
)


class TestFakeWorktreeBaseliner:
    @pytest.mark.asyncio
    async def test_default_range(self) -> None:
        bl = FakeWorktreeBaseliner()
        result = await bl.derive_git_range(worktree=Path("/r"))
        assert result == "HEAD~1...HEAD"
        assert bl.calls == [Path("/r")]

    @pytest.mark.asyncio
    async def test_custom_range(self) -> None:
        bl = FakeWorktreeBaseliner(git_range="abc...HEAD")
        result = await bl.derive_git_range(worktree=Path("/x"))
        assert result == "abc...HEAD"

    def test_protocol_check(self) -> None:
        b: WorktreeBaseliner = FakeWorktreeBaseliner()
        assert b is not None
