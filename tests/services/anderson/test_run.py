"""Tests for anderson_run — top-level Anderson dispatcher."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    DiffReviewInput,
    PlanReviewInput,
    ReviewFindings,
    SpecReviewInput,
)
from smith_acp.services.anderson.run import anderson_run
from smith_acp.shared import FakeLlmClient

_EMPTY_REVIEW = ReviewFindings(mode="review", findings=[])


class TestAndersonRun:
    @pytest.mark.asyncio
    async def test_dispatches_spec(self, tmp_path: Path) -> None:
        spec = tmp_path / "s.md"
        spec.write_text("# spec")
        msg = SpecReviewInput(mode="spec", artifact_path=spec, target_repo=tmp_path, round=1)
        llm = FakeLlmClient(agentic_session_script=[("spec", _EMPTY_REVIEW)])
        result = await anderson_run(msg, llm)
        assert isinstance(result, ReviewFindings)

    @pytest.mark.asyncio
    async def test_dispatches_plan(self, tmp_path: Path) -> None:
        plan = tmp_path / "p.md"
        plan.write_text("# plan")
        msg = PlanReviewInput(mode="plan", artifact_path=plan, target_repo=tmp_path, round=1)
        llm = FakeLlmClient(agentic_session_script=[("plan", _EMPTY_REVIEW)])
        result = await anderson_run(msg, llm)
        assert isinstance(result, ReviewFindings)

    @pytest.mark.asyncio
    async def test_dispatches_diff(self, tmp_path: Path) -> None:
        msg = DiffReviewInput(
            mode="diff",
            git_range="HEAD~1...HEAD",
            target_repo=tmp_path,
            worktree=tmp_path,
            round=1,
        )
        llm = FakeLlmClient(agentic_session_script=[("git_range", _EMPTY_REVIEW)])
        result = await anderson_run(msg, llm)
        assert isinstance(result, ReviewFindings)

    @pytest.mark.skip(reason="triage routing removed in P4.5-T6")
    @pytest.mark.asyncio
    async def test_dispatches_triage(self, tmp_path: Path) -> None:
        pass  # triage routing removed; test kept as placeholder for T6 cleanup


class TestAndersonRunExportedFromServices:
    def test_importable_from_services_package(self) -> None:
        from smith_acp.services import anderson_run as imported
        assert imported is anderson_run
