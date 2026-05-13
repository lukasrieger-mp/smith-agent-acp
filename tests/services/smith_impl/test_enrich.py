"""Tests for enrich_brief — agentic-session brief production."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.enrich import (
    _BriefDraft,  # pyright: ignore[reportPrivateUsage]
    enrich_brief,
)
from smith_acp.shared import FakeLlmClient


class TestEnrichBrief:
    @pytest.mark.asyncio
    async def test_writes_brief_md_with_session_body(self, tmp_path: Path) -> None:
        target_repo = tmp_path / "repo"
        target_repo.mkdir()
        brief_dir = tmp_path / "wt"
        brief_dir.mkdir()
        llm = FakeLlmClient(agentic_session_script=[
            ("Ticket APP-42", _BriefDraft(body="# brief\n\nuser wants X")),
        ])
        brief_path = await enrich_brief(
            ticket_key="APP-42",
            brief_dir=brief_dir,
            target_repo=target_repo,
            llm=llm,
        )
        assert brief_path == brief_dir / "brief.md"
        assert brief_path.read_text() == "# brief\n\nuser wants X"

    @pytest.mark.asyncio
    async def test_uses_agentic_session_not_call(self, tmp_path: Path) -> None:
        target_repo = tmp_path / "repo"
        target_repo.mkdir()
        llm = FakeLlmClient(agentic_session_script=[
            ("Ticket APP-1", _BriefDraft(body="x")),
        ])
        await enrich_brief(
            ticket_key="APP-1",
            brief_dir=tmp_path,
            target_repo=target_repo,
            llm=llm,
        )
        assert len(llm.session_calls) == 1
        assert len(llm.calls) == 0

    @pytest.mark.asyncio
    async def test_passes_target_repo_in_prompt(self, tmp_path: Path) -> None:
        target_repo = tmp_path / "repo"
        target_repo.mkdir()
        llm = FakeLlmClient(agentic_session_script=[
            ("Ticket APP-1", _BriefDraft(body="x")),
        ])
        await enrich_brief(
            ticket_key="APP-1",
            brief_dir=tmp_path,
            target_repo=target_repo,
            llm=llm,
        )
        assert len(llm.session_calls) == 1
        assert str(target_repo) in llm.session_calls[0].user
