"""Tests for inspect CLI commands."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from smith_acp.cli.main import app
from smith_acp.state import ActiveSmithPair, ActiveSmiths, StateStore, WatchdogConfig
from smith_acp.watchdog.cancellation_registry import FileCancellationRegistry


def _seed_active(tmp_path: Path, *roles: str) -> None:
    store = StateStore(tmp_path)
    pairs = ActiveSmiths()
    for i, r in enumerate(roles):
        pairs.add(ActiveSmithPair(
            smith_name=f"smith-{r}-{i}",
            role=r,  # type: ignore[arg-type]
            subject=f"S-{i}",
            run_id=f"run-{i}",
            started_at=datetime(2026, 5, 12, tzinfo=UTC),
        ))
    store.save_active_smiths(pairs)


class TestListActive:
    def test_lists_active_pairs(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(target_repo=tmp_path, jira_project_key="APP"))
        active = ActiveSmiths()
        active.add(ActiveSmithPair(
            smith_name="smith-impl-APP-1",
            role="impl",
            subject="APP-1",
            run_id="r1",
            started_at=datetime(2026, 5, 12, tzinfo=UTC),
        ))
        store.save_active_smiths(active)

        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(app, ["list-active"])
        assert result.exit_code == 0
        assert "smith-impl-APP-1" in result.stdout
        assert "APP-1" in result.stdout


class TestAgents:
    def test_agents_lists_three(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(target_repo=tmp_path, jira_project_key="APP"))
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(app, ["agents"])
        assert result.exit_code == 0
        for name in ("implement-ticket", "fix-pr", "status"):
            assert name in result.stdout


class TestDoctor:
    def test_doctor_reports_clean(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(target_repo=tmp_path, jira_project_key="APP"))
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(app, ["doctor"])
        assert result.exit_code == 0
        assert "ok" in result.stdout.lower()


class TestConfigGetSet:
    def test_config_get(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(
            target_repo=tmp_path,
            jira_project_key="APP",
            max_fix_rounds=7,
        ))
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(app, ["config", "get", "max_fix_rounds"])
        assert result.exit_code == 0
        assert "7" in result.stdout

    def test_config_set(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(target_repo=tmp_path, jira_project_key="APP"))
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(app, ["config", "set", "max_fix_rounds", "9"])
        assert result.exit_code == 0
        reloaded = store.load_config()
        assert reloaded.max_fix_rounds == 9


class TestListActiveRoleFilter:
    def test_no_filter(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.chdir(tmp_path)
        _seed_active(tmp_path, "impl", "fixer")
        result = CliRunner().invoke(app, ["list-active"])
        assert result.exit_code == 0
        assert "impl" in result.stdout
        assert "fixer" in result.stdout

    def test_filter_impl(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.chdir(tmp_path)
        _seed_active(tmp_path, "impl", "fixer")
        result = CliRunner().invoke(app, ["list-active", "--role", "impl"])
        assert result.exit_code == 0
        assert "fixer" not in result.stdout

    def test_invalid_role(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.chdir(tmp_path)
        _seed_active(tmp_path, "impl")
        result = CliRunner().invoke(app, ["list-active", "--role", "bogus"])
        assert result.exit_code == 2


class TestConfigShow:
    def test_dumps_json(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(
            target_repo=tmp_path,
            jira_project_key="APP",
        ))
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(app, ["config", "show"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["jira_project_key"] == "APP"

    def test_missing_config(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(app, ["config", "show"])
        assert result.exit_code == 1


class TestDoctorExtensions:
    def test_reports_stop_sentinel(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(
            target_repo=tmp_path,
            jira_project_key="APP",
        ))
        stop = tmp_path / ".smith" / "STOP"
        stop.parent.mkdir(parents=True, exist_ok=True)
        stop.write_text("")
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(app, ["doctor"])
        assert result.exit_code == 0
        assert "stop sentinel" in result.stdout

    def test_reports_pending_cancellations(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(
            target_repo=tmp_path,
            jira_project_key="APP",
        ))
        FileCancellationRegistry(tmp_path).request(subject="APP-1")
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(app, ["doctor"])
        assert result.exit_code == 0
        assert "pending cancellation" in result.stdout

    def test_reports_active_pairs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(
            target_repo=tmp_path,
            jira_project_key="APP",
        ))
        _seed_active(tmp_path, "impl", "fixer")
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(app, ["doctor"])
        assert result.exit_code == 0
        assert "active pair" in result.stdout
