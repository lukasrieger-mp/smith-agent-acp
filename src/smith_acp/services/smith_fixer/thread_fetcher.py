"""ThreadFetcher — fetch unresolved review threads for a PR.

Production: wraps `gh api graphql` to query the PR's review threads,
filters unresolved, and maps to typed ReviewThread instances. Tests
inject FakeThreadFetcher with pre-registered thread lists per PR.
"""
from __future__ import annotations

import subprocess
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict

from smith_acp.services.smith_fixer.review_thread import ReviewThread


class ThreadFetcher(Protocol):
    """Fetch unresolved review threads on one PR."""

    async def fetch(
        self, *, owner: str, repo: str, pr_number: int,
    ) -> list[ReviewThread]: ...


class FakeThreadFetcher:
    """Test double. Pre-register thread lists per pr_number."""

    def __init__(self) -> None:
        self._threads: dict[int, list[ReviewThread]] = {}
        self.calls: list[tuple[str, str, int]] = []

    def register(self, *, pr_number: int, threads: list[ReviewThread]) -> None:
        self._threads[pr_number] = list(threads)

    async def fetch(
        self, *, owner: str, repo: str, pr_number: int,
    ) -> list[ReviewThread]:
        self.calls.append((owner, repo, pr_number))
        return list(self._threads.get(pr_number, []))


_GH_GRAPHQL_QUERY = """
query($owner: String!, $repo: String!, $pr: Int!) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $pr) {
      reviewThreads(first: 100) {
        nodes {
          id
          isResolved
          path
          line
          comments(first: 1) {
            nodes { author { login } body }
          }
        }
      }
    }
  }
}
""".strip()


class _RawComment(BaseModel):
    model_config = ConfigDict(extra="ignore")
    author: dict[str, Any]
    body: str


class _RawCommentsConnection(BaseModel):
    model_config = ConfigDict(extra="ignore")
    nodes: list[_RawComment]


class _RawThread(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    isResolved: bool
    path: str
    line: int | None = None
    comments: _RawCommentsConnection


class _RawThreadsConnection(BaseModel):
    model_config = ConfigDict(extra="ignore")
    nodes: list[_RawThread]


class _RawPullRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    reviewThreads: _RawThreadsConnection


class _RawRepository(BaseModel):
    model_config = ConfigDict(extra="ignore")
    pullRequest: _RawPullRequest


class _RawData(BaseModel):
    model_config = ConfigDict(extra="ignore")
    repository: _RawRepository


class _RawResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    data: _RawData


class GhThreadFetcher:
    """Production ThreadFetcher — shells out to `gh api graphql`."""

    async def fetch(
        self, *, owner: str, repo: str, pr_number: int,
    ) -> list[ReviewThread]:
        result = subprocess.run(
            [
                "gh", "api", "graphql",
                "-f", f"query={_GH_GRAPHQL_QUERY}",
                "-F", f"owner={owner}",
                "-F", f"repo={repo}",
                "-F", f"pr={pr_number}",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"gh api graphql failed (exit {result.returncode}): {result.stderr}"
            )
        parsed = _RawResponse.model_validate_json(result.stdout)
        out: list[ReviewThread] = []
        for raw in parsed.data.repository.pullRequest.reviewThreads.nodes:
            if raw.isResolved:
                continue
            if not raw.comments.nodes:
                continue
            first = raw.comments.nodes[0]
            author = str(first.author.get("login", "unknown"))
            out.append(ReviewThread(
                thread_id=raw.id,
                path=raw.path,
                line=raw.line,
                body=first.body,
                author=author,
            ))
        return out
