"""Tests for anderson_run — top-level Anderson dispatcher."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from smith_acp.protocol import (
    DiffReviewInput,
    PlanReviewInput,
    ReviewFindings,
    SpecReviewInput,
    TriageDecision,
    TriageInput,
)
from smith_acp.services.anderson import plan_mode
from smith_acp.services.anderson.run import anderson_run
from smith_acp.services.anderson.spec_mode import _RawReview  # pyright: ignore[reportPrivateUsage]
from smith_acp.services.anderson.triage_mode import (
    _RawTriage,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.shared import FakeLlmClient


def _init_repo(repo: Path) -> str:
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    (repo / "f.txt").write_text("a")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)
    (repo / "f.txt").write_text("b")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "change"], cwd=repo, check=True)
    return "HEAD~1...HEAD"


class TestAndersonRun:
    @pytest.mark.asyncio
    async def test_dispatches_spec(self, tmp_path: Path) -> None:
        spec = tmp_path / "s.md"
        spec.write_text("# spec")
        msg = SpecReviewInput(mode="spec", artifact_path=spec, target_repo=tmp_path, round=1)
        llm = FakeLlmClient(call_script=[("spec", _RawReview(findings=[]))])
        result = await anderson_run(msg, llm)
        assert isinstance(result, ReviewFindings)

    @pytest.mark.asyncio
    async def test_dispatches_plan(self, tmp_path: Path) -> None:
        plan = tmp_path / "p.md"
        plan.write_text("# plan")
        msg = PlanReviewInput(mode="plan", artifact_path=plan, target_repo=tmp_path, round=1)
        llm = FakeLlmClient(call_script=[("plan", plan_mode._RawReview(findings=[]))])  # pyright: ignore[reportPrivateUsage]
        result = await anderson_run(msg, llm)
        assert isinstance(result, ReviewFindings)

    @pytest.mark.asyncio
    async def test_dispatches_diff(self, tmp_path: Path) -> None:
        git_range = _init_repo(tmp_path)
        msg = DiffReviewInput(
            mode="diff",
            git_range=git_range,
            target_repo=tmp_path,
            worktree=tmp_path,
            round=1,
        )
        llm = FakeLlmClient(call_script=[("diff", _RawReview(findings=[]))])
        result = await anderson_run(msg, llm)
        assert isinstance(result, ReviewFindings)

    @pytest.mark.asyncio
    async def test_dispatches_triage(self, tmp_path: Path) -> None:
        msg = TriageInput(
            mode="triage",
            thread_id="PRRT_x",
            finding_summary="x",
            proposed_action="dismiss-not-applicable",
            smith_reasoning="x",
            target_repo=tmp_path,
            worktree=tmp_path,
        )
        llm = FakeLlmClient(call_script=[("dismiss", _RawTriage(decision="hold", reason="x"))])
        result = await anderson_run(msg, llm)
        assert isinstance(result, TriageDecision)
        assert result.decision == "hold"


class TestAndersonRunExportedFromServices:
    def test_importable_from_services_package(self) -> None:
        from smith_acp.services import anderson_run as imported
        assert imported is anderson_run
