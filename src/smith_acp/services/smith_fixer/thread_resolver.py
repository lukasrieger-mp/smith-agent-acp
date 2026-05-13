"""ThreadResolver — marks a review thread as resolved on GitHub.

Production: wraps `gh api graphql` resolveReviewThread mutation.
Idempotent — already-resolved threads succeed silently.
"""
from __future__ import annotations

import subprocess
from typing import Protocol

_GH_RESOLVE_MUTATION = """
mutation($threadId: ID!) {
  resolveReviewThread(input: {threadId: $threadId}) {
    thread { id isResolved }
  }
}
""".strip()


class ThreadResolver(Protocol):
    """Mark one review thread as resolved."""

    async def resolve(self, *, thread_id: str) -> None: ...


class FakeThreadResolver:
    """Test double — records resolved thread_ids."""

    def __init__(self) -> None:
        self.resolved: list[str] = []
        self._fail_next: str | None = None

    def fail_next(self, error_message: str) -> None:
        self._fail_next = error_message

    async def resolve(self, *, thread_id: str) -> None:
        if self._fail_next is not None:
            msg = self._fail_next
            self._fail_next = None
            raise RuntimeError(msg)
        self.resolved.append(thread_id)


class GhThreadResolver:
    """Production ThreadResolver — shells out to `gh api graphql`."""

    async def resolve(self, *, thread_id: str) -> None:
        result = subprocess.run(
            [
                "gh", "api", "graphql",
                "-f", f"query={_GH_RESOLVE_MUTATION}",
                "-F", f"threadId={thread_id}",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"gh api graphql resolveReviewThread failed "
                f"(exit {result.returncode}): {result.stderr}"
            )
