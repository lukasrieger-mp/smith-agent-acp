"""Tests for Anderson prompt builders."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import (
    DiffReviewInput,
    FixerReviewInput,
    PlanReviewInput,
    PrReviewReport,
    SpecReviewInput,
    ThreadOutcome,
)
from smith_acp.services.anderson.prompts import (
    base_anderson_prompt,
    diff_review_prompt,
    fixer_review_prompt,
    plan_review_prompt,
    spec_review_prompt,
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
    def test_includes_mode_and_artifact_path(self) -> None:
        msg = SpecReviewInput(
            mode="spec",
            artifact_path=Path("/repos/x/docs/spec.md"),
            target_repo=Path("/repos/x"),
            round=1,
        )
        system, user = spec_review_prompt(msg)
        assert "spec" in system.lower()
        assert "/repos/x/docs/spec.md" in user

    def test_includes_tool_access_in_system(self) -> None:
        msg = SpecReviewInput(
            mode="spec",
            artifact_path=Path("/repos/x/docs/spec.md"),
            target_repo=Path("/repos/x"),
            round=1,
        )
        system, _user = spec_review_prompt(msg)
        assert "Tool access" in system or "tool" in system.lower()

    def test_includes_round_in_user(self) -> None:
        msg = SpecReviewInput(
            mode="spec",
            artifact_path=Path("/repos/x/docs/spec.md"),
            target_repo=Path("/repos/x"),
            round=2,
        )
        _system, user = spec_review_prompt(msg)
        assert "2" in user


class TestPlanReviewPrompt:
    def test_includes_mode_and_artifact_path(self) -> None:
        msg = PlanReviewInput(
            mode="plan",
            artifact_path=Path("/repos/x/docs/plan.md"),
            target_repo=Path("/repos/x"),
            round=1,
        )
        system, user = plan_review_prompt(msg)
        assert "plan" in system.lower()
        assert "/repos/x/docs/plan.md" in user

    def test_includes_tool_access_in_system(self) -> None:
        msg = PlanReviewInput(
            mode="plan",
            artifact_path=Path("/repos/x/docs/plan.md"),
            target_repo=Path("/repos/x"),
            round=1,
        )
        system, _user = plan_review_prompt(msg)
        assert "Tool access" in system or "tool" in system.lower()


class TestDiffReviewPrompt:
    def test_includes_claude_md_in_system(self) -> None:
        msg = DiffReviewInput(
            mode="diff",
            git_range="origin/develop...HEAD",
            target_repo=Path("/repos/x"),
            worktree=Path("/repos/x/wt"),
            round=1,
        )
        claude_md = _claude_md_with("Use Kotlin conventions XYZ")
        system, user = diff_review_prompt(msg, claude_md=claude_md)
        # CLAUDE.md content must appear in system prompt — context, not the artefact
        assert "Use Kotlin conventions XYZ" in system
        # git_range appears in user prompt
        assert "origin/develop...HEAD" in user
        # mode mentioned in system
        assert "diff" in system.lower()

    def test_empty_claude_md_no_placeholder(self) -> None:
        msg = DiffReviewInput(
            mode="diff",
            git_range="HEAD~1...HEAD",
            target_repo=Path("/repos/x"),
            worktree=Path("/repos/x/wt"),
            round=1,
        )
        system, _user = diff_review_prompt(msg, claude_md=_empty_claude_md())
        # Should not crash; should not include placeholder "None" text
        assert "None" not in system

    def test_includes_tool_access_in_system(self) -> None:
        msg = DiffReviewInput(
            mode="diff",
            git_range="HEAD~1...HEAD",
            target_repo=Path("/repos/x"),
            worktree=Path("/repos/x/wt"),
            round=1,
        )
        system, _user = diff_review_prompt(msg, claude_md=_empty_claude_md())
        assert "Tool access" in system or "tool" in system.lower()

    def test_includes_git_instruction_in_user(self) -> None:
        msg = DiffReviewInput(
            mode="diff",
            git_range="HEAD~1...HEAD",
            target_repo=Path("/repos/x"),
            worktree=Path("/repos/x/wt"),
            round=1,
        )
        _system, user = diff_review_prompt(msg, claude_md=_empty_claude_md())
        assert "git diff" in user


def _fixer_review_input(tmp_path: Path) -> FixerReviewInput:
    return FixerReviewInput(
        mode="fixer-review",
        pr_number=42,
        smith_report=PrReviewReport(
            thread_outcomes=[
                ThreadOutcome(thread_id="t1", action="fix", reasoning="null deref"),
                ThreadOutcome(
                    thread_id="t2",
                    action="dismiss-not-applicable",
                    reasoning="not our code",
                ),
            ],
            files_edited=["src/bar.py"],
            summary="fixed t1, dismissed t2",
        ),
        target_repo=tmp_path,
        worktree=tmp_path,
    )


class TestFixerReviewPrompt:
    def test_system_includes_base_anderson_persona(self, tmp_path: Path) -> None:
        system, _user = fixer_review_prompt(_fixer_review_input(tmp_path))
        base = base_anderson_prompt()
        assert base in system

    def test_system_includes_fixer_review_lens(self, tmp_path: Path) -> None:
        system, _user = fixer_review_prompt(_fixer_review_input(tmp_path))
        assert "Fixer review mode" in system
        assert "agree-fix" in system
        assert "disagree-must-fix" in system
        assert "overall_concerns" in system

    def test_system_includes_tool_access(self, tmp_path: Path) -> None:
        system, _user = fixer_review_prompt(_fixer_review_input(tmp_path))
        assert "Tool access" in system or "tool" in system.lower()

    def test_user_includes_pr_number(self, tmp_path: Path) -> None:
        _system, user = fixer_review_prompt(_fixer_review_input(tmp_path))
        assert "42" in user

    def test_user_includes_thread_ids(self, tmp_path: Path) -> None:
        _system, user = fixer_review_prompt(_fixer_review_input(tmp_path))
        assert "t1" in user
        assert "t2" in user

    def test_user_includes_thread_actions(self, tmp_path: Path) -> None:
        _system, user = fixer_review_prompt(_fixer_review_input(tmp_path))
        assert "fix" in user
        assert "dismiss-not-applicable" in user
