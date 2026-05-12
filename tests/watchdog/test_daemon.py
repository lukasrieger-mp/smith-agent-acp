"""Tests for Daemon — in-process process orchestrator (no fork)."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.state import StateStore, WatchdogConfig
from smith_acp.watchdog.daemon import Daemon
from smith_acp.watchdog.worker_spawner import FakeWorkerSpawner


@pytest.fixture
def target_repo(tmp_path: Path) -> Path:
    (tmp_path / ".smith").mkdir()
    config = WatchdogConfig(target_repo=tmp_path, jira_project_key="APP")
    StateStore(tmp_path).save_config(config)
    return tmp_path


class TestDaemonLifecycle:
    @pytest.mark.asyncio
    async def test_start_creates_dirs_and_pid_file(self, target_repo: Path) -> None:
        daemon = Daemon(target_repo=target_repo, spawner=FakeWorkerSpawner())
        await daemon.start()
        try:
            assert (target_repo / ".smith" / "worker-sockets").is_dir()
            assert (target_repo / ".smith" / "daemon.pid").exists()
        finally:
            await daemon.stop()

    @pytest.mark.asyncio
    async def test_stop_removes_pid_file(self, target_repo: Path) -> None:
        daemon = Daemon(target_repo=target_repo, spawner=FakeWorkerSpawner())
        await daemon.start()
        await daemon.stop()
        assert not (target_repo / ".smith" / "daemon.pid").exists()

    @pytest.mark.asyncio
    async def test_stop_is_idempotent(self, target_repo: Path) -> None:
        daemon = Daemon(target_repo=target_repo, spawner=FakeWorkerSpawner())
        await daemon.start()
        await daemon.stop()
        await daemon.stop()

    @pytest.mark.asyncio
    async def test_dispatcher_and_server_accessible_after_start(
        self, target_repo: Path,
    ) -> None:
        daemon = Daemon(target_repo=target_repo, spawner=FakeWorkerSpawner())
        await daemon.start()
        try:
            assert daemon.dispatcher is not None
            assert daemon.server is not None
        finally:
            await daemon.stop()
