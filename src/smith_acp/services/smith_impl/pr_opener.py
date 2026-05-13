"""PrOpener — abstraction over `gh pr create`.

Production: SubprocessPrOpener shells out to `gh pr create --draft ...`.
Tests inject FakePrOpener.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict


class PrOpenOutcome(BaseModel):
    """Result of attempting to open a PR."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    success: bool
    pr_url: str | None = None
    error_message: str | None = None


class PrOpener(Protocol):
    async def open(
        self,
        *,
        ticket_key: str,
        branch: str,
        worktree: Path,
        spec_path: Path,
        plan_path: Path,
        title: str,
        body: str,
    ) -> PrOpenOutcome: ...


class _FakePrOpenerCall(BaseModel):
    """Record of one FakePrOpener.open() invocation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ticket_key: str
    branch: str
    title: str
    body: str


class FakePrOpener:
    """Test double. Defaults to a canned GitHub URL.

    Records each .open() invocation in `.calls` for assertion purposes
    (title, body, ticket_key, branch).
    """

    _DEFAULT_URL = "https://github.com/myorg/repo/pull/1"

    def __init__(self) -> None:
        self._next_url: str | None = None
        self._next_failure: str | None = None
        self.calls: list[_FakePrOpenerCall] = []

    def next_url(self, url: str) -> None:
        self._next_url = url

    def fail_next(self, error_message: str) -> None:
        self._next_failure = error_message

    async def open(
        self,
        *,
        ticket_key: str,
        branch: str,
        worktree: Path,
        spec_path: Path,
        plan_path: Path,
        title: str,
        body: str,
    ) -> PrOpenOutcome:
        del worktree, spec_path, plan_path
        self.calls.append(_FakePrOpenerCall(
            ticket_key=ticket_key,
            branch=branch,
            title=title,
            body=body,
        ))
        if self._next_failure is not None:
            msg = self._next_failure
            self._next_failure = None
            return PrOpenOutcome(success=False, error_message=msg)
        url = self._next_url or self._DEFAULT_URL
        self._next_url = None
        return PrOpenOutcome(success=True, pr_url=url)


class SubprocessPrOpener:
    """Production PrOpener — shells out to `gh pr create --draft`.

    The --draft flag is HARDCODED and intentional: Smith's PRs must always
    be drafts for human review. There is no override. See
    feedback_smith_acp_always_draft_pr memory.
    """

    async def open(
        self,
        *,
        ticket_key: str,
        branch: str,
        worktree: Path,
        spec_path: Path,
        plan_path: Path,
        title: str,
        body: str,
    ) -> PrOpenOutcome:
        del ticket_key, branch, spec_path, plan_path
        proc = await asyncio.create_subprocess_exec(
            "gh", "pr", "create",
            "--draft",
            "--base", "main",
            "--title", title,
            "--body", body,
            "--label", "smith-authored",
            cwd=str(worktree),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_bytes, stderr_bytes = await proc.communicate()
        stdout = stdout_bytes.decode("utf-8", errors="replace").strip()
        stderr = stderr_bytes.decode("utf-8", errors="replace").strip()
        if proc.returncode != 0:
            return PrOpenOutcome(
                success=False,
                error_message=(stderr or stdout)[:500],
            )
        return PrOpenOutcome(success=True, pr_url=stdout)
