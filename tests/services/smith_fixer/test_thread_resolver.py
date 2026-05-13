"""Tests for ThreadResolver + FakeThreadResolver + GhThreadResolver."""
from __future__ import annotations

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_fixer.thread_resolver import (
    FakeThreadResolver,
    GhThreadResolver,
    ThreadResolver,
)


class TestFakeThreadResolver:
    @pytest.mark.asyncio
    async def test_records_resolve(self) -> None:
        r = FakeThreadResolver()
        await r.resolve(thread_id="t1")
        await r.resolve(thread_id="t2")
        assert r.resolved == ["t1", "t2"]

    @pytest.mark.asyncio
    async def test_fail_next(self) -> None:
        r = FakeThreadResolver()
        r.fail_next("nope")
        with pytest.raises(RuntimeError, match="nope"):
            await r.resolve(thread_id="t1")

    def test_protocol_check(self) -> None:
        r: ThreadResolver = FakeThreadResolver()
        assert r is not None


class TestGhThreadResolver:
    @pytest.mark.asyncio
    async def test_success(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "api", "graphql", fp.any()],
            stdout=b"{}", returncode=0,
        )
        await GhThreadResolver().resolve(thread_id="PRRT_1")

    @pytest.mark.asyncio
    async def test_failure_raises(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "api", "graphql", fp.any()],
            stdout=b"", stderr=b"thread not found", returncode=1,
        )
        with pytest.raises(RuntimeError, match="resolveReviewThread failed"):
            await GhThreadResolver().resolve(thread_id="PRRT_1")

    def test_protocol_check(self) -> None:
        r: ThreadResolver = GhThreadResolver()
        assert r is not None
