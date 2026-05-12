"""Tests for enrich_brief."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.enrich import enrich_brief
from smith_acp.shared import FakeLlmClient


class TestEnrichBrief:
    @pytest.mark.asyncio
    async def test_writes_brief_file(self, tmp_path: Path) -> None:
        from smith_acp.services.smith_impl.enrich import (
            _BriefDraft,  # pyright: ignore[reportPrivateUsage]
        )
        llm = FakeLlmClient(call_script=[
            ("write the brief", _BriefDraft(body="# Ticket APP-1234\n\nBrief text.")),
        ])
        brief_path = await enrich_brief(
            ticket_key="APP-1234", brief_dir=tmp_path, llm=llm,
        )
        assert brief_path == tmp_path / "brief.md"
        assert brief_path.exists()
        assert "Brief text" in brief_path.read_text()
