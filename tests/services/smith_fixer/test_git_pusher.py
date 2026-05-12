"""Tests for GitPusher + FakeGitPusher."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_fixer.git_pusher import (
    FakeGitPusher,
    GitPusher,
)


class TestFakeGitPusher:
    @pytest.mark.asyncio
    async def test_default_succeeds(self) -> None:
        pusher = FakeGitPusher()
        result = await pusher.push(worktree=Path("/r"), branch="task/x")
        assert result.success is True
        assert result.commits_pushed >= 0

    @pytest.mark.asyncio
    async def test_configurable_failure(self) -> None:
        pusher = FakeGitPusher()
        pusher.fail_next("network blip")
        result = await pusher.push(worktree=Path("/r"), branch="task/x")
        assert result.success is False
        assert result.error_message == "network blip"

    @pytest.mark.asyncio
    async def test_records_calls(self) -> None:
        pusher = FakeGitPusher()
        await pusher.push(worktree=Path("/r1"), branch="task/a")
        await pusher.push(worktree=Path("/r2"), branch="task/b")
        assert len(pusher.calls) == 2
        assert pusher.calls[0].branch == "task/a"

    def test_protocol_check(self) -> None:
        p: GitPusher = FakeGitPusher()
        assert p is not None
