"""Tests for open_pr."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.open_pr import open_pr
from smith_acp.services.smith_impl.pr_opener import FakePrOpener


class TestOpenPr:
    @pytest.mark.asyncio
    async def test_returns_pr_url(self, tmp_path: Path) -> None:
        opener = FakePrOpener()
        opener.next_url("https://github.com/myorg/repo/pull/99")
        result = await open_pr(
            ticket_key="APP-1234",
            branch="task/x",
            worktree=tmp_path,
            spec_path=tmp_path / "spec.md",
            plan_path=tmp_path / "plan.md",
            opener=opener,
            title="[APP-1234] x",
            body="body",
        )
        assert result.success is True
        assert result.pr_url == "https://github.com/myorg/repo/pull/99"
