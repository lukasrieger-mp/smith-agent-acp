"""Tests for SubprocessPrOpener."""
from __future__ import annotations

from pathlib import Path

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_impl.pr_opener import SubprocessPrOpener


class TestSubprocessPrOpener:
    @pytest.mark.asyncio
    async def test_success_returns_pr_url_from_stdout(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        fp.register(
            [
                "gh", "pr", "create",
                "--draft",
                "--base", "main",
                "--title", "[APP-1] x",
                "--body", "body",
                "--label", "smith-authored",
            ],
            stdout="https://github.com/x/y/pull/1\n",
            returncode=0,
        )
        result = await SubprocessPrOpener().open(
            ticket_key="APP-1",
            branch="task/x",
            worktree=tmp_path,
            spec_path=tmp_path / "spec.md",
            plan_path=tmp_path / "plan.md",
            title="[APP-1] x",
            body="body",
        )
        assert result.success
        assert result.pr_url == "https://github.com/x/y/pull/1"

    @pytest.mark.asyncio
    async def test_failure_returns_stderr_in_outcome(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        fp.register(
            [
                "gh", "pr", "create",
                "--draft",
                "--base", "main",
                "--title", "[APP-1] x",
                "--body", "body",
                "--label", "smith-authored",
            ],
            stderr="GraphQL: A pull request already exists\n",
            returncode=1,
        )
        result = await SubprocessPrOpener().open(
            ticket_key="APP-1",
            branch="task/x",
            worktree=tmp_path,
            spec_path=tmp_path / "spec.md",
            plan_path=tmp_path / "plan.md",
            title="[APP-1] x",
            body="body",
        )
        assert not result.success
        assert "already exists" in (result.error_message or "")

    @pytest.mark.asyncio
    async def test_draft_flag_is_always_present(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        """Smith's PRs MUST always be drafts. This test pins the invariant."""
        fp.register(
            [
                "gh", "pr", "create",
                "--draft",
                "--base", "main",
                "--title", "t",
                "--body", "b",
                "--label", "smith-authored",
            ],
            stdout="https://x/pull/1\n",
            returncode=0,
        )
        await SubprocessPrOpener().open(
            ticket_key="APP-1",
            branch="task/x",
            worktree=tmp_path,
            spec_path=tmp_path / "spec.md",
            plan_path=tmp_path / "plan.md",
            title="t",
            body="b",
        )
        calls = list(fp.calls)
        assert len(calls) == 1
        argv = list(calls[0])
        assert "--draft" in argv, (
            "SubprocessPrOpener must always pass --draft; "
            "see feedback_smith_acp_always_draft_pr memory"
        )

    @pytest.mark.asyncio
    async def test_smith_authored_label_is_attached(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        fp.register(
            [
                "gh", "pr", "create",
                "--draft",
                "--base", "main",
                "--title", "t",
                "--body", "b",
                "--label", "smith-authored",
            ],
            stdout="https://x/pull/1\n",
            returncode=0,
        )
        await SubprocessPrOpener().open(
            ticket_key="APP-1",
            branch="task/x",
            worktree=tmp_path,
            spec_path=tmp_path / "spec.md",
            plan_path=tmp_path / "plan.md",
            title="t",
            body="b",
        )
        calls = list(fp.calls)
        argv = list(calls[0])
        assert "smith-authored" in argv
