"""Tests for the policy engine — pure decision functions."""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from smith_acp.protocol import FixerOutcome
from smith_acp.state import ActiveSmithPair, ActiveSmiths, PrFixRound, WatchdogConfig
from smith_acp.watchdog import Dispatch, Escalate, Skip
from smith_acp.watchdog.policy import (
    apply_fixer_outcome,
    evaluate_jira_candidates,
    evaluate_pr_comments,
)


def _config(target: Path) -> WatchdogConfig:
    return WatchdogConfig(target_repo=target, jira_project_key="APP")


def _pair(name: str, role: Literal["impl", "fixer"], subject: str) -> ActiveSmithPair:
    return ActiveSmithPair(
        smith_name=name,
        role=role,
        subject=subject,
        run_id=f"r_{name}",
        started_at=datetime(2026, 5, 12, tzinfo=UTC),
    )


class TestEvaluateJiraCandidates:
    def test_skips_when_stopped(self, tmp_path: Path) -> None:
        d = evaluate_jira_candidates(
            candidates=["APP-1"],
            active=ActiveSmiths(),
            config=_config(tmp_path),
            watchdog_mode="full",
            stop_active=True,
        )
        assert isinstance(d, Skip)
        assert "stopped" in d.reason

    def test_skips_in_pr_only_mode(self, tmp_path: Path) -> None:
        d = evaluate_jira_candidates(
            candidates=["APP-1"],
            active=ActiveSmiths(),
            config=_config(tmp_path),
            watchdog_mode="pr-only",
            stop_active=False,
        )
        assert isinstance(d, Skip)
        assert "pr-only" in d.reason

    def test_skips_when_impl_cap_hit(self, tmp_path: Path) -> None:
        active = ActiveSmiths()
        active.add(_pair("smith-impl-APP-2", "impl", "APP-2"))
        active.add(_pair("smith-impl-APP-3", "impl", "APP-3"))
        d = evaluate_jira_candidates(
            candidates=["APP-1"],
            active=active,
            config=_config(tmp_path),
            watchdog_mode="full",
            stop_active=False,
        )
        assert isinstance(d, Skip)
        assert "impl cap 2/2" in d.reason

    def test_skips_when_all_candidates_in_flight(self, tmp_path: Path) -> None:
        active = ActiveSmiths()
        active.add(_pair("smith-impl-APP-1", "impl", "APP-1"))
        d = evaluate_jira_candidates(
            candidates=["APP-1"],
            active=active,
            config=_config(tmp_path),
            watchdog_mode="full",
            stop_active=False,
        )
        assert isinstance(d, Skip)
        assert "already in flight" in d.reason

    def test_dispatches_first_unclaimed_candidate(self, tmp_path: Path) -> None:
        active = ActiveSmiths()
        active.add(_pair("smith-impl-APP-1", "impl", "APP-1"))
        d = evaluate_jira_candidates(
            candidates=["APP-1", "APP-2", "APP-3"],
            active=active,
            config=_config(tmp_path),
            watchdog_mode="full",
            stop_active=False,
        )
        assert isinstance(d, Dispatch)
        assert d.role == "impl"
        assert d.subject == "APP-2"
        assert d.smith_name == "smith-impl-APP-2"

    def test_dispatches_first_candidate_when_empty(self, tmp_path: Path) -> None:
        d = evaluate_jira_candidates(
            candidates=["APP-5"],
            active=ActiveSmiths(),
            config=_config(tmp_path),
            watchdog_mode="full",
            stop_active=False,
        )
        assert isinstance(d, Dispatch)
        assert d.subject == "APP-5"

    def test_returns_skip_when_no_candidates(self, tmp_path: Path) -> None:
        d = evaluate_jira_candidates(
            candidates=[],
            active=ActiveSmiths(),
            config=_config(tmp_path),
            watchdog_mode="full",
            stop_active=False,
        )
        assert isinstance(d, Skip)


class TestEvaluatePrComments:
    def test_skips_when_stopped(self, tmp_path: Path) -> None:
        d = evaluate_pr_comments(
            pr_number=891,
            branch="task/x",
            active=ActiveSmiths(),
            rounds=None,
            config=_config(tmp_path),
            stop_active=True,
        )
        assert isinstance(d, Skip)
        assert "stopped" in d.reason

    def test_skips_when_pr_already_in_flight(self, tmp_path: Path) -> None:
        active = ActiveSmiths()
        active.add(_pair("smith-fixer-pr-891", "fixer", "891"))
        d = evaluate_pr_comments(
            pr_number=891,
            branch="task/x",
            active=active,
            rounds=None,
            config=_config(tmp_path),
            stop_active=False,
        )
        assert isinstance(d, Skip)
        assert "already on this PR" in d.reason

    def test_skips_when_fixer_cap_hit(self, tmp_path: Path) -> None:
        active = ActiveSmiths()
        active.add(_pair("smith-fixer-pr-1", "fixer", "1"))
        active.add(_pair("smith-fixer-pr-2", "fixer", "2"))
        d = evaluate_pr_comments(
            pr_number=891,
            branch="task/x",
            active=active,
            rounds=None,
            config=_config(tmp_path),
            stop_active=False,
        )
        assert isinstance(d, Skip)
        assert "fixer cap 2/2" in d.reason

    def test_escalates_at_round_cap(self, tmp_path: Path) -> None:
        now = datetime(2026, 5, 12, tzinfo=UTC)
        rounds = PrFixRound(pr_number=891, rounds=5, first_round_at=now, last_round_at=now)
        d = evaluate_pr_comments(
            pr_number=891,
            branch="task/x",
            active=ActiveSmiths(),
            rounds=rounds,
            config=_config(tmp_path),
            stop_active=False,
        )
        assert isinstance(d, Escalate)
        assert d.pr_number == 891
        assert d.label == "needs-human-attention"
        assert "5" in d.summary_comment

    def test_dispatches_below_round_cap(self, tmp_path: Path) -> None:
        now = datetime(2026, 5, 12, tzinfo=UTC)
        rounds = PrFixRound(pr_number=891, rounds=2, first_round_at=now, last_round_at=now)
        d = evaluate_pr_comments(
            pr_number=891,
            branch="task/app-1234",
            active=ActiveSmiths(),
            rounds=rounds,
            config=_config(tmp_path),
            stop_active=False,
        )
        assert isinstance(d, Dispatch)
        assert d.role == "fixer"
        assert d.subject == "891"
        assert d.smith_name == "smith-fixer-pr-891"

    def test_dispatches_when_no_rounds_yet(self, tmp_path: Path) -> None:
        d = evaluate_pr_comments(
            pr_number=891,
            branch="task/app-1234",
            active=ActiveSmiths(),
            rounds=None,
            config=_config(tmp_path),
            stop_active=False,
        )
        assert isinstance(d, Dispatch)
        assert d.smith_name == "smith-fixer-pr-891"


class TestApplyFixerOutcome:
    def test_first_round_creates_state(self) -> None:
        now = datetime(2026, 5, 12, 14, tzinfo=UTC)
        outcome = FixerOutcome(result="continuing", fix_count=2, dismiss_count=1)
        result = apply_fixer_outcome(current=None, outcome=outcome, pr_number=891, now=now)
        assert result.pr_number == 891
        assert result.rounds == 1
        assert result.fix_total == 2
        assert result.dismiss_total == 1
        assert result.augment_trigger_count == 1   # continuing → +1
        assert result.first_round_at == now
        assert result.last_round_at == now

    def test_subsequent_round_accumulates(self) -> None:
        first = datetime(2026, 5, 12, 14, tzinfo=UTC)
        later = datetime(2026, 5, 12, 16, tzinfo=UTC)
        current = PrFixRound(
            pr_number=891, rounds=2, fix_total=3, dismiss_total=4,
            augment_trigger_count=2, first_round_at=first, last_round_at=first,
        )
        outcome = FixerOutcome(result="continuing", fix_count=1, dismiss_count=2)
        result = apply_fixer_outcome(current=current, outcome=outcome, pr_number=891, now=later)
        assert result.rounds == 3
        assert result.fix_total == 4
        assert result.dismiss_total == 6
        assert result.augment_trigger_count == 3
        assert result.first_round_at == first
        assert result.last_round_at == later

    def test_converged_outcome_does_not_increment_trigger_count(self) -> None:
        first = datetime(2026, 5, 12, 14, tzinfo=UTC)
        later = datetime(2026, 5, 12, 16, tzinfo=UTC)
        current = PrFixRound(
            pr_number=891, rounds=2, augment_trigger_count=2,
            first_round_at=first, last_round_at=first,
        )
        outcome = FixerOutcome(result="converged", fix_count=0, dismiss_count=3)
        result = apply_fixer_outcome(current=current, outcome=outcome, pr_number=891, now=later)
        assert result.rounds == 3
        assert result.augment_trigger_count == 2

    def test_stuck_outcome_does_not_increment_trigger_count(self) -> None:
        first = datetime(2026, 5, 12, 14, tzinfo=UTC)
        later = datetime(2026, 5, 12, 16, tzinfo=UTC)
        current = PrFixRound(
            pr_number=891, rounds=1, augment_trigger_count=1,
            first_round_at=first, last_round_at=first,
        )
        outcome = FixerOutcome(result="stuck", reason="quality check failed", fix_count=1)
        result = apply_fixer_outcome(current=current, outcome=outcome, pr_number=891, now=later)
        assert result.rounds == 2
        assert result.augment_trigger_count == 1
