"""Tests for SubprocessFixApplier."""
from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import claude_agent_sdk
import pytest
from pytest_mock import MockerFixture
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_fixer.fix_applier import FixApplier
from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.services.smith_fixer.subprocess_fix_applier import SubprocessFixApplier


def _thread() -> ReviewThread:
    return ReviewThread(
        thread_id="t1",
        path="src/foo.py",
        line=42,
        body="add a null check",
        author="alice",
    )


async def _empty_query(*, prompt: str, options: object) -> AsyncIterator[object]:
    """Stand-in claude_agent_sdk.query that yields nothing.

    Async generator pattern: `if False: yield` makes this an async-generator
    function with zero yields. Calling it returns an empty async iterator.
    """
    del prompt, options
    if False:
        yield  # pragma: no cover


class TestSubprocessFixApplier:
    @pytest.mark.asyncio
    async def test_success_path(
        self, mocker: MockerFixture, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        mocker.patch.object(claude_agent_sdk, "query", side_effect=_empty_query)
        fp.register([fp.any()], stdout=b"checks ok\n", returncode=0)

        result = await SubprocessFixApplier().apply(thread=_thread(), worktree=tmp_path)
        assert result.success is True
        assert result.quality_check_passed is True

    @pytest.mark.asyncio
    async def test_quality_check_fails(
        self, mocker: MockerFixture, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        mocker.patch.object(claude_agent_sdk, "query", side_effect=_empty_query)
        fp.register([fp.any()], stdout=b"", stderr=b"lint errors\n", returncode=1)

        result = await SubprocessFixApplier().apply(thread=_thread(), worktree=tmp_path)
        assert result.success is False
        assert result.quality_check_passed is False
        assert "lint errors" in (result.error_message or "")

    @pytest.mark.asyncio
    async def test_sdk_error_returns_failure(
        self, mocker: MockerFixture, tmp_path: Path,
    ) -> None:
        async def _boom(*, prompt: str, options: object) -> AsyncIterator[object]:
            del prompt, options
            raise RuntimeError("boom")
            if False:  # pragma: no cover
                yield

        mocker.patch.object(claude_agent_sdk, "query", side_effect=_boom)

        result = await SubprocessFixApplier().apply(thread=_thread(), worktree=tmp_path)
        assert result.success is False
        assert "claude-agent-sdk query failed" in (result.error_message or "")

    def test_protocol_check(self) -> None:
        a: FixApplier = SubprocessFixApplier()
        assert a is not None
