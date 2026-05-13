"""Tests for review_diff — Anderson diff-mode agentic handler."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import DiffReviewInput, Finding, ReviewFindings
from smith_acp.services.anderson.diff_mode import review_diff
from smith_acp.shared import FakeLlmClient


def _diff_input(tmp_path: Path) -> DiffReviewInput:
    return DiffReviewInput(
        mode="diff",
        git_range="HEAD~1...HEAD",
        target_repo=tmp_path,
        worktree=tmp_path,
        round=1,
    )


class TestReviewDiff:
    @pytest.mark.asyncio
    async def test_returns_canned_findings(self, tmp_path: Path) -> None:
        canned = ReviewFindings(
            mode="review",
            findings=[
                Finding(
                    severity="high", confidence=90,
                    location="foo.kt:1", issue="!!", suggestion="requireNotNull",
                ),
            ],
        )
        llm = FakeLlmClient(agentic_session_script=[("git_range", canned)])
        result = await review_diff(_diff_input(tmp_path), llm)
        assert isinstance(result, ReviewFindings)
        assert len(result.findings) == 1

    @pytest.mark.asyncio
    async def test_empty_findings_passes_through(self, tmp_path: Path) -> None:
        canned = ReviewFindings(mode="review", findings=[])
        llm = FakeLlmClient(agentic_session_script=[("git_range", canned)])
        result = await review_diff(_diff_input(tmp_path), llm)
        assert result.findings == []

    @pytest.mark.asyncio
    async def test_includes_claude_md_in_prompt(self, tmp_path: Path) -> None:
        """If CLAUDE.md exists in the worktree, it goes into the system prompt."""
        (tmp_path / "CLAUDE.md").write_text("# Conventions\nNo `!!` allowed.\n")
        canned = ReviewFindings(mode="review", findings=[])
        llm = FakeLlmClient(agentic_session_script=[("git_range", canned)])
        await review_diff(_diff_input(tmp_path), llm)
        assert len(llm.session_calls) == 1
        system = llm.session_calls[0].system
        assert "Conventions" in system

    @pytest.mark.asyncio
    async def test_uses_run_agentic_session_not_call(self, tmp_path: Path) -> None:
        canned = ReviewFindings(mode="review", findings=[])
        llm = FakeLlmClient(agentic_session_script=[("git_range", canned)])
        await review_diff(_diff_input(tmp_path), llm)
        assert len(llm.session_calls) == 1
        assert len(llm.calls) == 0
