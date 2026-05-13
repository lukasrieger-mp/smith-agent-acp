"""WorktreeBaseliner — derives the git_range for an impl diff.

Production (SubprocessWorktreeBaseliner): runs
`git merge-base origin/main HEAD` to get the baseline commit, returns
"<baseline>...HEAD". Tests use FakeWorktreeBaseliner.
"""
from __future__ import annotations

import asyncio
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


class SubprocessWorktreeBaseliner:
    """Production WorktreeBaseliner — runs `git merge-base origin/main HEAD`.

    Returns a git_range of the form `<baseline>...HEAD`. Raises RuntimeError
    on subprocess failure or empty output — these are operator-setup errors
    (missing origin/main, detached HEAD), not stuck-gate conditions.
    """

    async def derive_git_range(self, *, worktree: Path) -> str:
        proc = await asyncio.create_subprocess_exec(
            "git", "merge-base", "origin/main", "HEAD",
            cwd=str(worktree),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_bytes, stderr_bytes = await proc.communicate()
        stdout = stdout_bytes.decode("utf-8", errors="replace").strip()
        stderr = stderr_bytes.decode("utf-8", errors="replace").strip()
        if proc.returncode != 0:
            raise RuntimeError(
                f"git merge-base failed (exit {proc.returncode}): {stderr[:500]}"
            )
        if not stdout:
            raise RuntimeError("git merge-base returned empty output")
        return f"{stdout}...HEAD"
