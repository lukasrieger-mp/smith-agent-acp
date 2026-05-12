"""Tests for the watchdog CLI subcommands."""
from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from smith_acp.cli.main import app


class TestWatchdogHelp:
    def test_watchdog_help_lists_subcommands(self) -> None:
        runner = CliRunner()
        result = runner.invoke(app, ["watchdog", "--help"])
        assert result.exit_code == 0
        for cmd in ("start", "stop", "status", "restart"):
            assert cmd in result.stdout


class TestWatchdogStatus:
    def test_status_when_no_daemon(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(app, ["watchdog", "status"])
        assert result.exit_code != 0  # no daemon = non-zero
        combined = result.stdout.lower() + (result.stderr or "").lower()
        assert "no daemon" in combined or "not running" in combined
