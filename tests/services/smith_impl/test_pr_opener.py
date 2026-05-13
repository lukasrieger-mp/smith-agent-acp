"""Tests for PrOpener + FakePrOpener."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.pr_opener import (
    FakePrOpener,
    PrOpener,
)


class TestFakePrOpener:
    @pytest.mark.asyncio
    async def test_default_returns_canned_url(self) -> None:
        opener = FakePrOpener()
        result = await opener.open(
            ticket_key="APP-1234",
            branch="task/foo",
            worktree=Path("/r"),
            spec_path=Path("/r/spec.md"),
            plan_path=Path("/r/plan.md"),
            title="[APP-1234] x",
            body="body",
        )
        assert result.success is True
        assert result.pr_url is not None
        assert "github.com" in result.pr_url

    @pytest.mark.asyncio
    async def test_configurable_url(self) -> None:
        opener = FakePrOpener()
        opener.next_url("https://github.com/myorg/repo/pull/42")
        result = await opener.open(
            ticket_key="x", branch="b",
            worktree=Path("/r"), spec_path=Path("/x"), plan_path=Path("/y"),
            title="t", body="b",
        )
        assert result.pr_url == "https://github.com/myorg/repo/pull/42"

    @pytest.mark.asyncio
    async def test_fail_next(self) -> None:
        opener = FakePrOpener()
        opener.fail_next("no commits to push")
        result = await opener.open(
            ticket_key="x", branch="b",
            worktree=Path("/r"), spec_path=Path("/x"), plan_path=Path("/y"),
            title="t", body="b",
        )
        assert result.success is False
        assert result.pr_url is None
        assert result.error_message == "no commits to push"

    def test_protocol_check(self) -> None:
        o: PrOpener = FakePrOpener()
        assert o is not None
