"""SummaryCommentPoster — posts a convergence summary comment on a PR.

Production: wraps `gh pr comment`. Tests use FakeSummaryCommentPoster.
"""
from __future__ import annotations

import subprocess
from typing import Protocol


class SummaryCommentPoster(Protocol):
    """Post one comment on a PR."""

    async def post(self, *, pr_number: int, body: str) -> None: ...


class FakeSummaryCommentPoster:
    """Test double — records posted comments per pr_number."""

    def __init__(self) -> None:
        self.posts: list[tuple[int, str]] = []
        self._fail_next: str | None = None

    def fail_next(self, error_message: str) -> None:
        self._fail_next = error_message

    async def post(self, *, pr_number: int, body: str) -> None:
        if self._fail_next is not None:
            msg = self._fail_next
            self._fail_next = None
            raise RuntimeError(msg)
        self.posts.append((pr_number, body))


class GhSummaryCommentPoster:
    """Production SummaryCommentPoster — shells out to `gh pr comment`."""

    async def post(self, *, pr_number: int, body: str) -> None:
        result = subprocess.run(
            ["gh", "pr", "comment", str(pr_number), "--body", body],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"gh pr comment failed (exit {result.returncode}): {result.stderr}"
            )
