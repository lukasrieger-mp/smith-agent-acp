"""Tests for SubprocessWorktreeBaseliner."""
from __future__ import annotations

from pathlib import Path

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_impl.worktree_baseliner import (
    SubprocessWorktreeBaseliner,
)


class TestSubprocessWorktreeBaseliner:
    @pytest.mark.asyncio
    async def test_returns_baseline_to_head_range(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        fp.register(
            ["git", "merge-base", "origin/main", "HEAD"],
            stdout="abc123def\n",
            returncode=0,
        )
        result = await SubprocessWorktreeBaseliner().derive_git_range(
            worktree=tmp_path,
        )
        assert result == "abc123def...HEAD"

    @pytest.mark.asyncio
    async def test_non_zero_exit_raises_runtime_error(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        fp.register(
            ["git", "merge-base", "origin/main", "HEAD"],
            stderr="fatal: Not a valid object name origin/main\n",
            returncode=128,
        )
        with pytest.raises(RuntimeError, match="git merge-base failed"):
            await SubprocessWorktreeBaseliner().derive_git_range(
                worktree=tmp_path,
            )

    @pytest.mark.asyncio
    async def test_empty_output_raises_runtime_error(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        fp.register(
            ["git", "merge-base", "origin/main", "HEAD"],
            stdout="\n",
            returncode=0,
        )
        with pytest.raises(RuntimeError, match="empty output"):
            await SubprocessWorktreeBaseliner().derive_git_range(
                worktree=tmp_path,
            )
