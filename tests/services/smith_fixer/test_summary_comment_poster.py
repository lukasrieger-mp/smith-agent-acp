"""Tests for SummaryCommentPoster + FakeSummaryCommentPoster + GhSummaryCommentPoster."""
from __future__ import annotations

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_fixer.summary_comment_poster import (
    FakeSummaryCommentPoster,
    GhSummaryCommentPoster,
    SummaryCommentPoster,
)


class TestFakeSummaryCommentPoster:
    @pytest.mark.asyncio
    async def test_records_post(self) -> None:
        p = FakeSummaryCommentPoster()
        await p.post(pr_number=891, body="converged")
        assert p.posts == [(891, "converged")]

    @pytest.mark.asyncio
    async def test_fail_next(self) -> None:
        p = FakeSummaryCommentPoster()
        p.fail_next("nope")
        with pytest.raises(RuntimeError, match="nope"):
            await p.post(pr_number=1, body="x")

    def test_protocol_check(self) -> None:
        p: SummaryCommentPoster = FakeSummaryCommentPoster()
        assert p is not None


class TestGhSummaryCommentPoster:
    @pytest.mark.asyncio
    async def test_success(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "pr", "comment", "891", "--body", fp.any()],
            stdout=b"https://github.com/x/y/pull/891#issuecomment-1\n",
            returncode=0,
        )
        await GhSummaryCommentPoster().post(pr_number=891, body="converged after 3 rounds")

    @pytest.mark.asyncio
    async def test_failure_raises(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "pr", "comment", fp.any()],
            stdout=b"", stderr=b"auth required", returncode=1,
        )
        with pytest.raises(RuntimeError, match="gh pr comment failed"):
            await GhSummaryCommentPoster().post(pr_number=1, body="x")

    def test_protocol_check(self) -> None:
        p: SummaryCommentPoster = GhSummaryCommentPoster()
        assert p is not None
