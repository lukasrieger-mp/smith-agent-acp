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
