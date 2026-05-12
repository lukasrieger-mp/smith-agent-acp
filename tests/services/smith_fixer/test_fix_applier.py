"""Tests for FixApplier + FakeFixApplier."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_fixer.fix_applier import (
    FakeFixApplier,
    FixApplier,
    FixOutcome,
)
from smith_acp.services.smith_fixer.review_thread import ReviewThread


class TestFakeFixApplier:
    @pytest.mark.asyncio
    async def test_returns_canned_outcome(self) -> None:
        applier = FakeFixApplier()
        applier.register_outcome(
            thread_id="PRRT_x",
            outcome=FixOutcome(success=True, quality_check_passed=True),
        )
        thread = ReviewThread(
            thread_id="PRRT_x", path="src/foo.kt", line=42,
            body="x", author="alice",
        )
        result = await applier.apply(thread=thread, worktree=Path("/r"))
        assert result.success is True

    @pytest.mark.asyncio
    async def test_default_outcome_is_success(self) -> None:
        applier = FakeFixApplier()
        thread = ReviewThread(
            thread_id="PRRT_unregistered", path="src/foo.kt", line=1,
            body="x", author="a",
        )
        result = await applier.apply(thread=thread, worktree=Path("/r"))
        assert result.success is True
        assert result.quality_check_passed is True

    def test_protocol_check(self) -> None:
        a: FixApplier = FakeFixApplier()
        assert a is not None
