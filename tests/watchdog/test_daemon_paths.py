"""Tests for DaemonPaths — typed access to daemon runtime paths."""
from __future__ import annotations

from pathlib import Path

from smith_acp.watchdog.daemon_paths import DaemonPaths


class TestDaemonPaths:
    def test_paths(self, tmp_path: Path) -> None:
        paths = DaemonPaths(target_repo=tmp_path)
        assert paths.socket == tmp_path / ".smith" / "daemon.sock"
        assert paths.pid_file == tmp_path / ".smith" / "daemon.pid"
        assert paths.log_file == tmp_path / ".smith" / "daemon.log"
        assert paths.worker_sockets_dir == tmp_path / ".smith" / "worker-sockets"

    def test_ensure_dirs_creates_smith_and_worker_sockets(self, tmp_path: Path) -> None:
        paths = DaemonPaths(target_repo=tmp_path)
        assert not (tmp_path / ".smith").exists()
        paths.ensure_dirs()
        assert (tmp_path / ".smith").is_dir()
        assert (tmp_path / ".smith" / "worker-sockets").is_dir()

    def test_ensure_dirs_idempotent(self, tmp_path: Path) -> None:
        paths = DaemonPaths(target_repo=tmp_path)
        paths.ensure_dirs()
        paths.ensure_dirs()
