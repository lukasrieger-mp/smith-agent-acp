"""Tests for triage_dismissal — Anderson triage-mode handler."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import TriageDecision, TriageInput
from smith_acp.services.anderson.triage_mode import (
    _RawTriage,  # pyright: ignore[reportPrivateUsage]
    triage_dismissal,
)
from smith_acp.shared import FakeLlmClient


def _input(repo: Path, *, thread_id: str = "PRRT_x") -> TriageInput:
    return TriageInput(
        mode="triage",
        thread_id=thread_id,
        finding_summary="Null check missing on line 5",
        proposed_action="dismiss-not-applicable",
        smith_reasoning="The cast is guarded above.",
        target_repo=repo,
        worktree=repo,
    )


class TestTriageDismissal:
    @pytest.mark.asyncio
    async def test_returns_drop_when_llm_returns_drop(self, tmp_path: Path) -> None:
        msg = _input(tmp_path)
        llm = FakeLlmClient(call_script=[
            ("dismiss", _RawTriage(decision="drop", reason="Smith's reasoning is sound")),
        ])
        result = await triage_dismissal(msg, llm)
        assert isinstance(result, TriageDecision)
        assert result.decision == "drop"
        assert "sound" in result.reason

    @pytest.mark.asyncio
    async def test_returns_hold_when_llm_returns_hold(self, tmp_path: Path) -> None:
        msg = _input(tmp_path)
        llm = FakeLlmClient(call_script=[
            ("dismiss", _RawTriage(decision="hold", reason="The guard is missing")),
        ])
        result = await triage_dismissal(msg, llm)
        assert result.decision == "hold"

    @pytest.mark.asyncio
    async def test_returns_escalate_when_llm_returns_escalate(self, tmp_path: Path) -> None:
        msg = _input(tmp_path)
        llm = FakeLlmClient(call_script=[
            ("dismiss", _RawTriage(decision="escalate", reason="needs human")),
        ])
        result = await triage_dismissal(msg, llm)
        assert result.decision == "escalate"

    @pytest.mark.asyncio
    async def test_invalid_decision_falls_back_to_hold(self, tmp_path: Path) -> None:
        """Default-to-hold: if the LLM returns garbage, we hold rather than drop."""
        msg = _input(tmp_path)
        llm = FakeLlmClient(call_script=[
            ("dismiss", _RawTriage(decision="maybe", reason="ambiguous response")),
        ])
        result = await triage_dismissal(msg, llm)
        assert result.decision == "hold"
        assert "invalid" in result.reason.lower() or "ambiguous" in result.reason.lower()

    @pytest.mark.asyncio
    async def test_injects_claude_md_into_system_prompt(self, tmp_path: Path) -> None:
        (tmp_path / "CLAUDE.md").write_text("Kotlin: no `!!` allowed")
        msg = _input(tmp_path)
        llm = FakeLlmClient(call_script=[
            ("dismiss", _RawTriage(decision="hold", reason="x")),
        ])
        await triage_dismissal(msg, llm)
        assert len(llm.calls) == 1
        assert "no `!!` allowed" in llm.calls[0].system

    @pytest.mark.asyncio
    async def test_includes_smith_reasoning_in_user_prompt(self, tmp_path: Path) -> None:
        msg = TriageInput(
            mode="triage",
            thread_id="PRRT_x",
            finding_summary="x",
            proposed_action="dismiss-not-applicable",
            smith_reasoning="DISTINCTIVE_MARKER_TEXT",
            target_repo=tmp_path,
            worktree=tmp_path,
        )
        llm = FakeLlmClient(call_script=[
            ("DISTINCTIVE_MARKER_TEXT", _RawTriage(decision="drop", reason="x")),
        ])
        result = await triage_dismissal(msg, llm)
        assert result.decision == "drop"
