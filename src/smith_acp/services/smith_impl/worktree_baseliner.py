"""WorktreeBaseliner — derives the git_range for an impl diff.

Production (Phase 5.x): runs `git merge-base HEAD origin/main` to get the
baseline commit, returns "<baseline>...HEAD". Tests use FakeWorktreeBaseliner.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol


class WorktreeBaseliner(Protocol):
    async def derive_git_range(self, *, worktree: Path) -> str: ...


class FakeWorktreeBaseliner:
    """Test double — returns a fixed git_range string."""

    def __init__(self, git_range: str = "HEAD~1...HEAD") -> None:
        self._git_range = git_range
        self.calls: list[Path] = []

    async def derive_git_range(self, *, worktree: Path) -> str:
        self.calls.append(worktree)
        return self._git_range
