"""Tests for install_guards — block network argv, pass local through."""
from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

import pytest

from smith_acp.testing.external_call_blocked_error import ExternalCallBlockedError
from smith_acp.testing.subprocess_guard import install_guards


class TestInstallGuardsSync:
    def test_blocks_gh(self, monkeypatch: pytest.MonkeyPatch) -> None:
        install_guards(monkeypatch)
        with pytest.raises(ExternalCallBlockedError):
            subprocess.run(["gh", "pr", "create"])

    def test_blocks_git_push(self, monkeypatch: pytest.MonkeyPatch) -> None:
        install_guards(monkeypatch)
        with pytest.raises(ExternalCallBlockedError):
            subprocess.run(["git", "push", "origin", "main"])

    def test_allows_local_git(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    ) -> None:
        install_guards(monkeypatch)
        result = subprocess.run(
            ["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True,
        )
        assert result.returncode == 0
        assert (tmp_path / ".git").is_dir()

    def test_allows_true(self, monkeypatch: pytest.MonkeyPatch) -> None:
        install_guards(monkeypatch)
        result = subprocess.run(["true"])
        assert result.returncode == 0


class TestInstallGuardsAsync:
    @pytest.mark.asyncio
    async def test_blocks_gh(self, monkeypatch: pytest.MonkeyPatch) -> None:
        install_guards(monkeypatch)
        with pytest.raises(ExternalCallBlockedError):
            await asyncio.create_subprocess_exec("gh", "pr", "list")

    @pytest.mark.asyncio
    async def test_allows_local(self, monkeypatch: pytest.MonkeyPatch) -> None:
        install_guards(monkeypatch)
        proc = await asyncio.create_subprocess_exec(
            "true",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await proc.communicate()
        assert proc.returncode == 0
