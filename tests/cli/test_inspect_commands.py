"""Tests for inspect CLI commands."""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from smith_acp.cli.main import app
from smith_acp.state import ActiveSmithPair, ActiveSmiths, StateStore, WatchdogConfig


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
