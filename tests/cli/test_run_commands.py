"""Tests for `smith implement` / `fix` / `abort`."""
from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from smith_acp.cli.main import app
from smith_acp.state import StateStore, WatchdogConfig


class TestImplementCommand:
    def test_implement_returns_canned_outcome(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        config = WatchdogConfig(target_repo=tmp_path, jira_project_key="APP")
        store = StateStore(tmp_path)
        store.save_config(config)

        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(app, ["implement", "APP-1234"])
        assert result.exit_code == 0
        assert "success" in result.stdout
        assert "https://github.com/stub" in result.stdout


class TestFixCommand:
    def test_fix_returns_canned_outcome(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        config = WatchdogConfig(target_repo=tmp_path, jira_project_key="APP")
        store = StateStore(tmp_path)
        store.save_config(config)

        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(app, ["fix", "891", "--branch", "task/x"])
        assert result.exit_code == 0
        assert "converged" in result.stdout


class TestAbortCommand:
    def test_writes_cancellation(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from smith_acp.watchdog.cancellation_registry import FileCancellationRegistry

        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(app, ["abort", "APP-1234"])
        assert result.exit_code == 0
        assert "APP-1234" in result.stdout

        registry = FileCancellationRegistry(tmp_path)
        assert registry.is_pending(subject="APP-1234") is True

    def test_writes_with_reason(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from smith_acp.watchdog.cancellation_registry import FileCancellationRegistry

        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(app, ["abort", "891", "--reason", "operator override"])
        assert result.exit_code == 0
        assert "operator override" in result.stdout

        registry = FileCancellationRegistry(tmp_path)
        pending = registry.list_pending()
        assert len(pending) == 1
        assert pending[0].reason == "operator override"

    def test_idempotent(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Calling abort twice doesn't error."""
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result1 = runner.invoke(app, ["abort", "x"])
        result2 = runner.invoke(app, ["abort", "x"])
        assert result1.exit_code == 0
        assert result2.exit_code == 0
