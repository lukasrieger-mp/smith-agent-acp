"""Tests for find_daemon_socket — cwd-up walk."""
from __future__ import annotations

import os
import socket
from pathlib import Path

from smith_acp.watchdog.socket_discovery import find_daemon_socket


def _make_uds(path: Path) -> None:
    """Create a real Unix domain socket file at `path`.

    Binds via a relative path from a chdir context to dodge macOS's
    ~104-char AF_UNIX sun_path limit (pytest tmp_path can exceed it).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    cwd = Path.cwd()
    try:
        os.chdir(path.parent)
        s.bind(path.name)
    finally:
        os.chdir(cwd)
        s.close()


class TestFindDaemonSocket:
    def test_finds_in_current_dir(self, tmp_path: Path) -> None:
        _make_uds(tmp_path / ".smith" / "daemon.sock")
        result = find_daemon_socket(start=tmp_path)
        assert result == tmp_path / ".smith" / "daemon.sock"

    def test_finds_in_ancestor(self, tmp_path: Path) -> None:
        _make_uds(tmp_path / ".smith" / "daemon.sock")
        nested = tmp_path / "src" / "main" / "kotlin"
        nested.mkdir(parents=True)
        result = find_daemon_socket(start=nested)
        assert result == tmp_path / ".smith" / "daemon.sock"

    def test_returns_none_when_no_socket(self, tmp_path: Path) -> None:
        result = find_daemon_socket(start=tmp_path)
        assert result is None

    def test_returns_innermost_when_nested_repos(self, tmp_path: Path) -> None:
        outer = tmp_path
        inner = tmp_path / "inner"
        inner.mkdir()
        _make_uds(outer / ".smith" / "daemon.sock")
        _make_uds(inner / ".smith" / "daemon.sock")
        result = find_daemon_socket(start=inner)
        assert result == inner / ".smith" / "daemon.sock"
