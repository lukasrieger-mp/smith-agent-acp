"""Smoke tests for the smith CLI entrypoint."""
from __future__ import annotations

from typer.testing import CliRunner

from smith_acp.cli.main import app


def test_cli_shows_help() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "smith" in result.stdout.lower()


def test_cli_has_no_commands_yet() -> None:
    """Phase 0+1: the CLI is just the empty Typer app. Commands land in Phase 2."""
    runner = CliRunner()
    result = runner.invoke(app, [])
    # Empty Typer apps with no commands exit 0 and show help, or 2 (usage error).
    assert result.exit_code in (0, 2)
