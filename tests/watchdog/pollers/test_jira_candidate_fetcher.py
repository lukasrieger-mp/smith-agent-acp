"""Tests for FakeJiraCandidateFetcher."""
from __future__ import annotations

import pytest

from smith_acp.watchdog.pollers.jira_candidate_fetcher import (
    FakeJiraCandidateFetcher,
    JiraCandidateFetcher,
)


class TestFakeJiraCandidateFetcher:
    @pytest.mark.asyncio
    async def test_default_empty(self) -> None:
        f = FakeJiraCandidateFetcher()
        assert await f.fetch() == []
        assert f.fetch_count == 1

    @pytest.mark.asyncio
    async def test_script_pops_in_order(self) -> None:
        f = FakeJiraCandidateFetcher(script=[["APP-1"], ["APP-1", "APP-2"]])
        assert await f.fetch() == ["APP-1"]
        assert await f.fetch() == ["APP-1", "APP-2"]
        assert await f.fetch() == []
        assert f.fetch_count == 3

    @pytest.mark.asyncio
    async def test_enqueue(self) -> None:
        f = FakeJiraCandidateFetcher()
        f.enqueue(["X-1"])
        assert await f.fetch() == ["X-1"]

    def test_protocol_check(self) -> None:
        f: JiraCandidateFetcher = FakeJiraCandidateFetcher()
        assert f is not None
