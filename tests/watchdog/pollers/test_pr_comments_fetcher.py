"""Tests for FakePrCommentsFetcher."""
from __future__ import annotations

import pytest

from smith_acp.watchdog.pollers.pr_comments_fetcher import (
    FakePrCommentsFetcher,
    PrCommentsFetcher,
    PrThreadsSnapshot,
)


class TestFakePrCommentsFetcher:
    @pytest.mark.asyncio
    async def test_default_empty_snapshot(self) -> None:
        f = FakePrCommentsFetcher()
        snap = await f.fetch(pr_number=891)
        assert snap.pr_number == 891
        assert snap.unresolved_thread_ids == []

    @pytest.mark.asyncio
    async def test_enqueue_returns_in_order(self) -> None:
        f = FakePrCommentsFetcher()
        f.enqueue(PrThreadsSnapshot(
            pr_number=891, branch="task/x", unresolved_thread_ids=["A"],
        ))
        f.enqueue(PrThreadsSnapshot(
            pr_number=891, branch="task/x", unresolved_thread_ids=["A", "B"],
        ))
        s1 = await f.fetch(pr_number=891)
        s2 = await f.fetch(pr_number=891)
        s3 = await f.fetch(pr_number=891)
        assert s1.unresolved_thread_ids == ["A"]
        assert s2.unresolved_thread_ids == ["A", "B"]
        assert s3.unresolved_thread_ids == []
        assert s3.branch == "task/x"

    @pytest.mark.asyncio
    async def test_per_pr_isolation(self) -> None:
        f = FakePrCommentsFetcher()
        f.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b1", unresolved_thread_ids=["x"],
        ))
        f.enqueue(PrThreadsSnapshot(
            pr_number=2, branch="b2", unresolved_thread_ids=["y"],
        ))
        s1 = await f.fetch(pr_number=1)
        s2 = await f.fetch(pr_number=2)
        assert s1.unresolved_thread_ids == ["x"]
        assert s2.unresolved_thread_ids == ["y"]

    def test_protocol_check(self) -> None:
        p: PrCommentsFetcher = FakePrCommentsFetcher()
        assert p is not None
