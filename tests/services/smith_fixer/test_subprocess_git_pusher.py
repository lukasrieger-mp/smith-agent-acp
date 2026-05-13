"""Tests for SubprocessGitPusher."""
from __future__ import annotations

from pathlib import Path

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_fixer.git_pusher import GitPusher
from smith_acp.services.smith_fixer.subprocess_git_pusher import SubprocessGitPusher


class TestSubprocessGitPusher:
    @pytest.mark.asyncio
    async def test_success_with_new_branch(self, fp: FakeProcess, tmp_path: Path) -> None:
        fp.register(
            ["git", "push", "--porcelain", "origin", "task/x"],
            stdout=b"*\trefs/heads/new:refs/heads/new\t[new branch]\n"
                   b"Done\n",
            returncode=0,
        )
        result = await SubprocessGitPusher().push(worktree=tmp_path, branch="task/x")
        assert result.success is True
        assert result.commits_pushed == 1

    @pytest.mark.asyncio
    async def test_up_to_date_no_commits(self, fp: FakeProcess, tmp_path: Path) -> None:
        fp.register(
            ["git", "push", "--porcelain", "origin", "task/x"],
            stdout=b"=\trefs/heads/task/x:refs/heads/task/x\t[up to date]\nDone\n",
            returncode=0,
        )
        result = await SubprocessGitPusher().push(worktree=tmp_path, branch="task/x")
        assert result.success is True
        assert result.commits_pushed == 0

    @pytest.mark.asyncio
    async def test_failure_propagates_stderr(self, fp: FakeProcess, tmp_path: Path) -> None:
        fp.register(
            ["git", "push", "--porcelain", "origin", "task/x"],
            stdout=b"", stderr=b"fatal: remote rejected\n",
            returncode=1,
        )
        result = await SubprocessGitPusher().push(worktree=tmp_path, branch="task/x")
        assert result.success is False
        assert "remote rejected" in (result.error_message or "")

    def test_protocol_check(self) -> None:
        p: GitPusher = SubprocessGitPusher()
        assert p is not None
