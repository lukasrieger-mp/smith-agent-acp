"""Tests for the triage classifier."""
from __future__ import annotations

import pytest

from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.services.smith_fixer.triage_classifier import (
    _RawClassification,  # pyright: ignore[reportPrivateUsage]
    classify_thread,
)
from smith_acp.shared import FakeLlmClient


class TestClassifyThread:
    @pytest.mark.asyncio
    async def test_returns_fix(self) -> None:
        thread = ReviewThread(
            thread_id="PRRT_x", path="src/foo.kt", line=42,
            body="Real bug here", author="alice",
        )
        llm = FakeLlmClient(call_script=[
            ("classify", _RawClassification(
                action="fix", reasoning="actual bug",
            )),
        ])
        result = await classify_thread(thread=thread, llm=llm)
        assert result.action == "fix"
        assert result.reasoning == "actual bug"

    @pytest.mark.asyncio
    async def test_returns_dismiss_not_applicable(self) -> None:
        thread = ReviewThread(
            thread_id="PRRT_x", path="src/foo.kt", line=42,
            body="Add tests for a file we didn't touch", author="alice",
        )
        llm = FakeLlmClient(call_script=[
            ("classify", _RawClassification(
                action="dismiss-not-applicable",
                reasoning="this PR doesn't touch that file",
            )),
        ])
        result = await classify_thread(thread=thread, llm=llm)
        assert result.action == "dismiss-not-applicable"

    @pytest.mark.asyncio
    async def test_invalid_action_falls_back_to_fix(self) -> None:
        """Default-to-fix on garbage: better to do the work than dismiss silently."""
        thread = ReviewThread(
            thread_id="PRRT_x", path="src/foo.kt", line=42,
            body="x", author="a",
        )
        llm = FakeLlmClient(call_script=[
            ("classify", _RawClassification(
                action="maybe",
                reasoning="ambiguous",
            )),
        ])
        result = await classify_thread(thread=thread, llm=llm)
        assert result.action == "fix"
        assert "ambiguous" in result.reasoning.lower() or "invalid" in result.reasoning.lower()
