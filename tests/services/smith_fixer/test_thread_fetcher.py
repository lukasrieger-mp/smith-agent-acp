"""Tests for ThreadFetcher + FakeThreadFetcher + GhThreadFetcher."""
from __future__ import annotations

import json
from typing import Any

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.services.smith_fixer.thread_fetcher import (
    FakeThreadFetcher,
    GhThreadFetcher,
    ThreadFetcher,
)


class TestFakeThreadFetcher:
    @pytest.mark.asyncio
    async def test_returns_canned(self) -> None:
        f = FakeThreadFetcher()
        f.register(pr_number=891, threads=[
            ReviewThread(thread_id="t1", path="x.py", line=1, body="b", author="a"),
        ])
        result = await f.fetch(owner="o", repo="r", pr_number=891)
        assert len(result) == 1
        assert result[0].thread_id == "t1"
        assert f.calls == [("o", "r", 891)]

    @pytest.mark.asyncio
    async def test_default_empty(self) -> None:
        f = FakeThreadFetcher()
        result = await f.fetch(owner="o", repo="r", pr_number=1)
        assert result == []

    def test_protocol_check(self) -> None:
        t: ThreadFetcher = FakeThreadFetcher()
        assert t is not None


def _graphql_response(threads: list[dict[str, Any]]) -> bytes:
    return json.dumps({
        "data": {
            "repository": {
                "pullRequest": {
                    "reviewThreads": {"nodes": threads},
                },
            },
        },
    }).encode()


class TestGhThreadFetcher:
    @pytest.mark.asyncio
    async def test_parses_unresolved_threads(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "api", "graphql", fp.any()],
            stdout=_graphql_response([
                {
                    "id": "PRRT_1",
                    "isResolved": False,
                    "path": "src/foo.kt",
                    "line": 42,
                    "comments": {
                        "nodes": [{
                            "author": {"login": "alice"},
                            "body": "fix this",
                        }],
                    },
                },
                {
                    "id": "PRRT_2",
                    "isResolved": True,
                    "path": "src/bar.kt",
                    "line": 1,
                    "comments": {
                        "nodes": [{
                            "author": {"login": "bob"},
                            "body": "resolved",
                        }],
                    },
                },
            ]),
            returncode=0,
        )

        f = GhThreadFetcher()
        result = await f.fetch(owner="myorg", repo="repo", pr_number=891)
        assert len(result) == 1
        assert result[0].thread_id == "PRRT_1"
        assert result[0].path == "src/foo.kt"
        assert result[0].author == "alice"

    @pytest.mark.asyncio
    async def test_skips_thread_with_no_comments(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "api", "graphql", fp.any()],
            stdout=_graphql_response([
                {
                    "id": "PRRT_x",
                    "isResolved": False,
                    "path": "x.kt",
                    "line": 1,
                    "comments": {"nodes": []},
                },
            ]),
        )
        result = await GhThreadFetcher().fetch(owner="o", repo="r", pr_number=1)
        assert result == []

    @pytest.mark.asyncio
    async def test_gh_failure_raises(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "api", "graphql", fp.any()],
            stdout=b"", stderr=b"auth required", returncode=1,
        )
        with pytest.raises(RuntimeError, match="gh api graphql failed"):
            await GhThreadFetcher().fetch(owner="o", repo="r", pr_number=1)

    def test_protocol_check(self) -> None:
        t: ThreadFetcher = GhThreadFetcher()
        assert t is not None
