"""Tests for JiraClaimer + FakeJiraClaimer."""
from __future__ import annotations

import pytest

from smith_acp.services.smith_impl.jira_claimer import (
    FakeJiraClaimer,
    JiraClaimer,
)


class TestFakeJiraClaimer:
    @pytest.mark.asyncio
    async def test_default_succeeds(self) -> None:
        claimer = FakeJiraClaimer()
        result = await claimer.claim(ticket_key="APP-1234")
        assert result.success is True
        assert claimer.calls == ["APP-1234"]

    @pytest.mark.asyncio
    async def test_fail_next(self) -> None:
        claimer = FakeJiraClaimer()
        claimer.fail_next("transition rejected")
        result = await claimer.claim(ticket_key="APP-1234")
        assert result.success is False
        assert result.error_message == "transition rejected"

    @pytest.mark.asyncio
    async def test_records_multiple_calls(self) -> None:
        claimer = FakeJiraClaimer()
        await claimer.claim(ticket_key="APP-1")
        await claimer.claim(ticket_key="APP-2")
        assert claimer.calls == ["APP-1", "APP-2"]

    def test_protocol_check(self) -> None:
        c: JiraClaimer = FakeJiraClaimer()
        assert c is not None
