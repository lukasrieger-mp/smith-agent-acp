"""Tests for Anderson prompt builders."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import (
    DiffReviewInput,
    PlanReviewInput,
    SpecReviewInput,
    TriageInput,
)
from smith_acp.services.anderson.prompts import (
    base_anderson_prompt,
    diff_review_prompt,
    plan_review_prompt,
    spec_review_prompt,
    triage_prompt,
)
from smith_acp.shared import ClaudeMdContext


def _empty_claude_md() -> ClaudeMdContext:
    return ClaudeMdContext(sources=[], rendered="")


def _claude_md_with(text: str) -> ClaudeMdContext:
    from smith_acp.shared import ClaudeMdSource
    src = ClaudeMdSource(path=Path("/repos/x/CLAUDE.md"), content=text, is_local=False)
    return ClaudeMdContext(sources=[src], rendered=text)


class TestBaseAndersonPrompt:
    def test_mentions_adversarial_role(self) -> None:
        p = base_anderson_prompt()
        assert "anderson" in p.lower() or "adversarial" in p.lower()
        assert "confidence" in p.lower()
        assert "80" in p


class TestSpecReviewPrompt:
    def test_includes_mode_and_artifact(self) -> None:
        msg = SpecReviewInput(
            mode="spec",
            artifact_path=Path("/repos/x/docs/spec.md"),
            target_repo=Path("/repos/x"),
            round=1,
        )
        system, user = spec_review_prompt(msg, artifact_content="# Spec content\n- bullet\n")
        assert "spec" in system.lower()
        assert "# Spec content" in user
        assert "bullet" in user


class TestPlanReviewPrompt:
    def test_includes_mode_and_artifact(self) -> None:
        msg = PlanReviewInput(
            mode="plan",
            artifact_path=Path("/repos/x/docs/plan.md"),
            target_repo=Path("/repos/x"),
            round=1,
        )
        system, user = plan_review_prompt(msg, artifact_content="# Plan content")
        assert "plan" in system.lower()
        assert "# Plan content" in user


class TestDiffReviewPrompt:
    def test_includes_diff_and_claude_md(self) -> None:
        msg = DiffReviewInput(
            mode="diff",
            git_range="origin/develop...HEAD",
            target_repo=Path("/repos/x"),
            worktree=Path("/repos/x/wt"),
            round=1,
        )
        diff = "diff --git a/foo.kt b/foo.kt\n+something"
        claude_md = _claude_md_with("Use Kotlin conventions XYZ")
        system, user = diff_review_prompt(msg, diff_text=diff, claude_md=claude_md)
        # CLAUDE.md content must appear (in system prompt — context, not the artefact)
        assert "Use Kotlin conventions XYZ" in system
        # diff appears in user prompt
        assert "diff --git" in user
        assert "something" in user
        # mode mentioned in system
        assert "diff" in system.lower()


class TestTriagePrompt:
    def test_includes_finding_and_smith_reasoning(self) -> None:
        msg = TriageInput(
            mode="triage",
            thread_id="PRRT_abc",
            finding_summary="Null check missing on line 42",
            proposed_action="dismiss-not-applicable",
            smith_reasoning="The cast is guarded by isNullOrEmpty above.",
            target_repo=Path("/repos/x"),
            worktree=Path("/repos/x/wt"),
        )
        claude_md = _claude_md_with("Kotlin conventions")
        system, user = triage_prompt(msg, code_context="    val foo = bar!!", claude_md=claude_md)
        # Triage mode mentioned
        assert "triage" in system.lower() or "dismissal" in system.lower()
        # Default-to-hold guidance for dismiss-not-worth-it cases (mentioned in lens)
        assert "hold" in system.lower()
        # Finding text + smith's reasoning in user prompt
        assert "Null check missing" in user
        assert "isNullOrEmpty" in user
        # Code context too
        assert "val foo" in user
        # CLAUDE.md
        assert "Kotlin conventions" in system

    def test_handles_empty_claude_md_gracefully(self) -> None:
        msg = TriageInput(
            mode="triage",
            thread_id="x",
            finding_summary="x",
            proposed_action="dismiss-not-applicable",
            smith_reasoning="x",
            target_repo=Path("/repos/x"),
            worktree=Path("/repos/x/wt"),
        )
        system, _user = triage_prompt(msg, code_context="", claude_md=_empty_claude_md())
        # Should not crash; should not include placeholder "None" text
        assert "None" not in system or system.count("None") == 0
