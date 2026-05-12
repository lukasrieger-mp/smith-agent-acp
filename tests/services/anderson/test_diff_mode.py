"""Tests for review_diff — Anderson diff-mode handler."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from smith_acp.protocol import DiffReviewInput, ReviewFindings
from smith_acp.services.anderson.diff_mode import review_diff
from smith_acp.services.anderson.spec_mode import (
    _RawFinding,  # pyright: ignore[reportPrivateUsage]
    _RawReview,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.shared import FakeLlmClient


def _setup_git_repo_with_diff(repo: Path) -> str:
    """Initialise a git repo at `repo` with two commits; return the range expr."""
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    (repo / "foo.kt").write_text("fun hello() = \"hi\"\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=repo, check=True)
    (repo / "foo.kt").write_text("fun hello() = \"changed!!\"\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "change"], cwd=repo, check=True)
    return "HEAD~1...HEAD"


class TestReviewDiff:
    @pytest.mark.asyncio
    async def test_runs_git_diff_and_filters_findings(self, tmp_path: Path) -> None:
        repo = tmp_path
        git_range = _setup_git_repo_with_diff(repo)

        # Drop a CLAUDE.md to verify it's loaded into the prompt
        (repo / "CLAUDE.md").write_text("# Conventions\nNo `!!` allowed.\n")

        msg = DiffReviewInput(
            mode="diff",
            git_range=git_range,
            target_repo=repo,
            worktree=repo,
            round=1,
        )

        canned = _RawReview(findings=[
            _RawFinding(severity="high", confidence=90, location="foo.kt:1",
                        issue="`!!` violates CLAUDE.md", suggestion="use requireNotNull"),
            _RawFinding(severity="low", confidence=70, location="foo.kt:1",
                        issue="trivial", suggestion="ignore"),  # filtered (conf < 80)
        ])
        llm = FakeLlmClient(call_script=[("git diff", canned)])

        result = await review_diff(msg, llm)
        assert isinstance(result, ReviewFindings)
        assert len(result.findings) == 1
        assert result.findings[0].confidence == 90

        # Verify the LLM call received the diff content + CLAUDE.md
        assert len(llm.calls) == 1
        call = llm.calls[0]
        # diff content should appear in the user prompt
        assert "foo.kt" in call.user
        assert "changed!!" in call.user
        # CLAUDE.md content should appear in the system prompt (not the user)
        assert "No `!!` allowed" in call.system

    @pytest.mark.asyncio
    async def test_handles_missing_claude_md(self, tmp_path: Path) -> None:
        """If no CLAUDE.md exists in the hierarchy, the handler still runs."""
        repo = tmp_path
        git_range = _setup_git_repo_with_diff(repo)

        msg = DiffReviewInput(
            mode="diff",
            git_range=git_range,
            target_repo=repo,
            worktree=repo,
            round=1,
        )
        llm = FakeLlmClient(call_script=[("git diff", _RawReview(findings=[]))])
        result = await review_diff(msg, llm)
        assert result.findings == []
