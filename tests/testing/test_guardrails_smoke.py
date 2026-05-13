"""End-to-end smoke: confirm the guards are wired in conftest."""
from __future__ import annotations

import asyncio
import os
import socket
import subprocess
from pathlib import Path

import pytest

from smith_acp.testing.external_call_blocked_error import ExternalCallBlockedError


class TestSubprocessGuardrails:
    def test_gh_subprocess_blocked(self) -> None:
        with pytest.raises(ExternalCallBlockedError):
            subprocess.run(["gh", "pr", "create"])

    def test_curl_subprocess_blocked(self) -> None:
        with pytest.raises(ExternalCallBlockedError):
            subprocess.run(["curl", "https://example.com"])

    def test_git_push_blocked(self) -> None:
        with pytest.raises(ExternalCallBlockedError):
            subprocess.run(["git", "push", "origin", "main"])

    @pytest.mark.asyncio
    async def test_async_gh_blocked(self) -> None:
        with pytest.raises(ExternalCallBlockedError):
            await asyncio.create_subprocess_exec("gh", "pr", "list")

    def test_local_git_init_works(self, tmp_path: Path) -> None:
        result = subprocess.run(
            ["git", "init", "-q", "-b", "main"],
            cwd=tmp_path,
            check=True,
        )
        assert result.returncode == 0
        assert (tmp_path / ".git").is_dir()


class TestSocketGuardrails:
    def test_inet_socket_blocked(self) -> None:
        from pytest_socket import SocketBlockedError  # type: ignore[import-untyped]

        with pytest.raises(SocketBlockedError):
            socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    def test_unix_socket_allowed(self, tmp_path: Path) -> None:
        sock_path = tmp_path / "s.sock"
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        cwd = Path.cwd()
        try:
            os.chdir(tmp_path)
            s.bind(sock_path.name)
        finally:
            os.chdir(cwd)
            s.close()
        assert sock_path.exists()
