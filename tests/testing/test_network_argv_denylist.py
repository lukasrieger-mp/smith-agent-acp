"""Tests for is_network_command."""
from __future__ import annotations

import pytest

from smith_acp.testing.network_argv_denylist import is_network_command


class TestIsNetworkCommand:
    @pytest.mark.parametrize("argv", [
        ["gh", "pr", "create"],
        ["gh"],
        ["/usr/local/bin/gh", "pr", "create"],
        ["curl", "https://example.com"],
        ["wget", "https://x.y"],
        ["ssh", "host"],
        ["scp", "a", "b"],
        ["git", "push", "origin"],
        ["git", "fetch"],
        ["git", "pull"],
        ["git", "clone", "git@x"],
        ["git", "ls-remote"],
        ["git", "remote", "add", "origin", "x"],
    ])
    def test_blocks_network(self, argv: list[str]) -> None:
        assert is_network_command(argv) is True

    @pytest.mark.parametrize("argv", [
        ["git", "init"],
        ["git", "add", "."],
        ["git", "commit", "-m", "x"],
        ["git", "log"],
        ["git", "diff"],
        ["git", "config", "user.email", "x"],
        ["git", "rev-parse", "HEAD"],
        ["git", "merge-base", "HEAD", "main"],
        ["git", "status"],
        ["git", "branch"],
        ["git"],
        ["true"],
        ["false"],
        ["python", "-c", "print(1)"],
        ["bash", "-c", "echo hi"],
        ["uv", "run", "pytest"],
    ])
    def test_allows_local(self, argv: list[str]) -> None:
        assert is_network_command(argv) is False

    def test_empty(self) -> None:
        assert is_network_command([]) is False
