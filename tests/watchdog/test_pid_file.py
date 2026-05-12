"""Tests for PidFile — daemon process tracking."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from smith_acp.watchdog.pid_file import PidFile


class TestPidFile:
    def test_write_and_read(self, tmp_path: Path) -> None:
        pf = PidFile(tmp_path / "daemon.pid")
        pf.write(12345)
        assert pf.read() == 12345

    def test_read_missing_returns_none(self, tmp_path: Path) -> None:
        pf = PidFile(tmp_path / "daemon.pid")
        assert pf.read() is None

    def test_read_corrupt_returns_none(self, tmp_path: Path) -> None:
        path = tmp_path / "daemon.pid"
        path.write_text("not-a-number")
        pf = PidFile(path)
        assert pf.read() is None

    def test_remove(self, tmp_path: Path) -> None:
        pf = PidFile(tmp_path / "daemon.pid")
        pf.write(12345)
        pf.remove()
        assert pf.read() is None

    def test_remove_missing_is_noop(self, tmp_path: Path) -> None:
        pf = PidFile(tmp_path / "daemon.pid")
        pf.remove()

    def test_is_alive_for_current_process(self, tmp_path: Path) -> None:
        pf = PidFile(tmp_path / "daemon.pid")
        pf.write(os.getpid())
        assert pf.is_alive() is True

    def test_is_alive_for_dead_pid(self, tmp_path: Path) -> None:
        proc = subprocess.Popen(["true"])
        proc.wait()
        dead_pid = proc.pid
        pf = PidFile(tmp_path / "daemon.pid")
        pf.write(dead_pid)
        assert pf.is_alive() is False

    def test_is_alive_no_pidfile(self, tmp_path: Path) -> None:
        pf = PidFile(tmp_path / "daemon.pid")
        assert pf.is_alive() is False
