"""Tests for the StateStore — typed disk I/O with atomic semantics."""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.state import (
    ActiveSmithPair,
    ActiveSmiths,
    Notification,
    PrFixRound,
    StateStore,
    WatchdogConfig,
)
from smith_acp.state.notification_payload import JiraNewCandidatesPayload, PrNewCommentsPayload


@pytest.fixture
def target_repo(tmp_path: Path) -> Path:
    """A target-repo-like tmp_path with .smith/ ready."""
    (tmp_path / ".smith").mkdir()
    return tmp_path


class TestActiveSmithsIO:
    def test_load_missing_returns_empty(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        assert store.load_active_smiths() == ActiveSmiths()

    def test_save_then_load_roundtrip(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        state = ActiveSmiths()
        state.add(ActiveSmithPair(
            smith_name="smith-impl-APP-1",
            role="impl",
            subject="APP-1",
            run_id="r1",
            started_at=datetime(2026, 5, 12, tzinfo=UTC),
        ))
        store.save_active_smiths(state)
        assert store.load_active_smiths() == state

    def test_save_is_atomic_no_lingering_tmp(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        store.save_active_smiths(ActiveSmiths())
        tmp_files = list((target_repo / ".smith" / "state").glob("*.tmp"))
        assert tmp_files == []

    def test_load_invalid_json_raises_validation_error(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        bad = target_repo / ".smith" / "state" / "active_smiths.json"
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_text('{"pairs": [{"role": "ticket"}]}')   # legacy v1 role
        with pytest.raises(ValidationError):
            store.load_active_smiths()


class TestWatchdogConfigIO:
    def test_load_missing_raises(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        with pytest.raises(FileNotFoundError):
            store.load_config()

    def test_save_then_load(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        config = WatchdogConfig(
            target_repo=target_repo,
            jira_project_key="APP",
            max_fix_rounds=7,
        )
        store.save_config(config)
        assert store.load_config() == config


class TestPrFixRoundIO:
    def test_load_missing_returns_none(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        assert store.load_pr_fix_round(891) is None

    def test_save_then_load(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        now = datetime(2026, 5, 12, tzinfo=UTC)
        round_state = PrFixRound(
            pr_number=891,
            rounds=3,
            first_round_at=now,
            last_round_at=now,
        )
        store.save_pr_fix_round(round_state)
        assert store.load_pr_fix_round(891) == round_state

    def test_delete_pr_fix_round(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        now = datetime(2026, 5, 12, tzinfo=UTC)
        store.save_pr_fix_round(PrFixRound(
            pr_number=891,
            rounds=1,
            first_round_at=now,
            last_round_at=now,
        ))
        store.delete_pr_fix_round(891)
        assert store.load_pr_fix_round(891) is None

    def test_delete_missing_is_noop(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        store.delete_pr_fix_round(99999)   # must not raise


class TestNotificationLog:
    def test_append_creates_jsonl(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        store.append_notification(Notification(
            received_at=datetime(2026, 5, 12, tzinfo=UTC),
            payload=JiraNewCandidatesPayload(
                kind="jira.new_candidates",
                candidate_keys=["APP-1"],
            ),
        ))
        log_path = target_repo / ".smith" / "state" / "notifications.jsonl"
        assert log_path.exists()
        lines = log_path.read_text().splitlines()
        assert len(lines) == 1
        assert "jira.new_candidates" in lines[0]

    def test_append_multiple(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        for i in range(3):
            store.append_notification(Notification(
                received_at=datetime(2026, 5, 12, tzinfo=UTC),
                payload=PrNewCommentsPayload(
                    kind="pr.new_comments",
                    pr_number=i + 1,
                    branch="task/branch",
                    new_thread_ids=[],
                ),
            ))
        lines = (target_repo / ".smith" / "state" / "notifications.jsonl").read_text().splitlines()
        assert len(lines) == 3
