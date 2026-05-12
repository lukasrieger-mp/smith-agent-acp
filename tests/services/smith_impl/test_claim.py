"""Tests for claim_ticket."""
from __future__ import annotations

import pytest

from smith_acp.services.smith_impl.claim import claim_ticket
from smith_acp.services.smith_impl.jira_claimer import FakeJiraClaimer


class TestClaimTicket:
    @pytest.mark.asyncio
    async def test_succeeds(self) -> None:
        claimer = FakeJiraClaimer()
        result = await claim_ticket(ticket_key="APP-1234", claimer=claimer)
        assert result.success is True
        assert claimer.calls == ["APP-1234"]

    @pytest.mark.asyncio
    async def test_propagates_failure(self) -> None:
        claimer = FakeJiraClaimer()
        claimer.fail_next("transition rejected")
        result = await claim_ticket(ticket_key="x", claimer=claimer)
        assert result.success is False
