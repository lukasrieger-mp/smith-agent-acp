"""Tests for smith-impl gate prompts."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import Finding
from smith_acp.services.smith_impl.prompts import (
    IMPL_SYSTEM_PROMPT_CONFIDENT,
    IMPL_SYSTEM_PROMPT_DEFAULT,
    PLAN_SYSTEM_PROMPT,
    SPEC_SYSTEM_PROMPT,
    build_impl_user_prompt,
    build_plan_user_prompt,
    build_spec_user_prompt,
    render_prior_findings,
)


def _finding(severity: str = "high") -> Finding:
    return Finding(
        severity=severity,  # pyright: ignore[reportArgumentType]
        confidence=90,
        location="src/foo.py:42",
        issue="missing null check",
        suggestion="add a None guard before the deref",
    )


class TestRenderPriorFindings:
    def test_empty_on_round_one(self) -> None:
        assert render_prior_findings(None, 1) == ""

    def test_empty_when_no_high_severity(self) -> None:
        assert render_prior_findings([_finding(severity="low")], 2) == ""

    def test_renders_high_severity_findings(self) -> None:
        text = render_prior_findings([_finding()], 2)
        assert "Anderson's findings from round 1" in text
        assert "src/foo.py:42" in text
        assert "missing null check" in text
        assert "add a None guard" in text

    def test_filters_out_low_severity(self) -> None:
        text = render_prior_findings(
            [_finding(severity="high"), _finding(severity="low")], 2,
        )
        assert text.count("src/foo.py:42") == 1


class TestSpecUserPrompt:
    def test_round_one_no_findings_section(self) -> None:
        prompt = build_spec_user_prompt(
            brief_path=Path("/wt/brief.md"),
            ticket_key="APP-1",
            prior_artifact_path=None,
            prior_findings=None,
            round_num=1,
        )
        assert "APP-1" in prompt
        assert "brief.md" in prompt
        assert "Anderson's findings" not in prompt
        assert "prior_artifact_path" not in prompt

    def test_round_two_includes_prior_artifact_and_findings(self) -> None:
        prompt = build_spec_user_prompt(
            brief_path=Path("/wt/brief.md"),
            ticket_key="APP-1",
            prior_artifact_path=Path("/repo/docs/spec.md"),
            prior_findings=[_finding()],
            round_num=2,
        )
        assert "/repo/docs/spec.md" in prompt
        assert "Anderson's findings from round 1" in prompt
        assert "missing null check" in prompt


class TestPlanUserPrompt:
    def test_round_one(self) -> None:
        prompt = build_plan_user_prompt(
            spec_path=Path("/repo/docs/spec.md"),
            ticket_key="APP-1",
            prior_artifact_path=None,
            prior_findings=None,
            round_num=1,
        )
        assert "spec.md" in prompt
        assert "Anderson's findings" not in prompt


class TestImplUserPrompt:
    def test_round_one(self) -> None:
        prompt = build_impl_user_prompt(
            plan_path=Path("/repo/docs/plan.md"),
            worktree=Path("/wt"),
            ticket_key="APP-1",
            prior_findings=None,
            round_num=1,
        )
        assert "plan.md" in prompt
        assert "/wt" in prompt
        assert "Anderson's findings" not in prompt

    def test_round_two_with_findings(self) -> None:
        prompt = build_impl_user_prompt(
            plan_path=Path("/repo/docs/plan.md"),
            worktree=Path("/wt"),
            ticket_key="APP-1",
            prior_findings=[_finding()],
            round_num=2,
        )
        assert "Anderson's findings from round 1" in prompt


class TestSystemPrompts:
    def test_spec_prompt_mentions_brainstorming(self) -> None:
        assert "brainstorming" in SPEC_SYSTEM_PROMPT

    def test_plan_prompt_mentions_writing_plans(self) -> None:
        assert "writing-plans" in PLAN_SYSTEM_PROMPT

    def test_impl_default_mentions_quality_check(self) -> None:
        assert "quality-check.sh" in IMPL_SYSTEM_PROMPT_DEFAULT
        assert "until it passes" in IMPL_SYSTEM_PROMPT_DEFAULT
        assert "Iterate" in IMPL_SYSTEM_PROMPT_DEFAULT

    def test_impl_confident_skips_quality_check(self) -> None:
        assert "skip the `./quality-check.sh` loop" in IMPL_SYSTEM_PROMPT_CONFIDENT
        assert "CONFIDENT" in IMPL_SYSTEM_PROMPT_CONFIDENT
