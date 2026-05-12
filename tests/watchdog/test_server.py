"""Tests for WatchdogServer — ACP agent declarations."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    FixerOutcome,
    ImplementTicketOutcome,
)
from smith_acp.state import StateStore, WatchdogConfig
from smith_acp.watchdog.dispatcher import Dispatcher
from smith_acp.watchdog.server import WatchdogServer
from smith_acp.watchdog.worker_spawner import FakeWorkerSpawner


@pytest.fixture
def target_repo(tmp_path: Path) -> Path:
    (tmp_path / ".smith").mkdir()
    return tmp_path


@pytest.fixture
def config(target_repo: Path) -> WatchdogConfig:
    return WatchdogConfig(target_repo=target_repo, jira_project_key="APP")


class TestWatchdogServer:
    def test_lists_three_agents(self, target_repo: Path, config: WatchdogConfig) -> None:
        store = StateStore(target_repo)
        store.save_config(config)
        dispatcher = Dispatcher(config=config, store=store, spawner=FakeWorkerSpawner())
        server = WatchdogServer(
            dispatcher=dispatcher,
            socket_path=target_repo / ".smith" / "daemon.sock",
        )
        names = server.list_agents()
        assert set(names) == {"implement-ticket", "fix-pr", "status"}

    @pytest.mark.asyncio
    async def test_implement_ticket_dispatches(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        store = StateStore(target_repo)
        store.save_config(config)
        spawner = FakeWorkerSpawner()
        spawner.register(
            "smith-impl",
            lambda _: ImplementTicketOutcome(result="success", pr_url="https://x/p/1"),
        )
        dispatcher = Dispatcher(config=config, store=store, spawner=spawner)
        server = WatchdogServer(
            dispatcher=dispatcher,
            socket_path=target_repo / ".smith" / "daemon.sock",
        )
        result = await server.run_agent("implement-ticket", {"ticket_key": "APP-1"})
        assert result["result"] == "success"
        assert result["pr_url"] == "https://x/p/1"

    @pytest.mark.asyncio
    async def test_fix_pr_dispatches(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        store = StateStore(target_repo)
        store.save_config(config)
        spawner = FakeWorkerSpawner()
        spawner.register(
            "smith-fixer",
            lambda _: FixerOutcome(result="converged", dismiss_count=3),
        )
        dispatcher = Dispatcher(config=config, store=store, spawner=spawner)
        server = WatchdogServer(
            dispatcher=dispatcher,
            socket_path=target_repo / ".smith" / "daemon.sock",
        )
        result = await server.run_agent("fix-pr", {"pr_number": 891, "branch": "task/x"})
        assert result["result"] == "converged"

    @pytest.mark.asyncio
    async def test_status_returns_active_counts(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        store = StateStore(target_repo)
        store.save_config(config)
        dispatcher = Dispatcher(config=config, store=store, spawner=FakeWorkerSpawner())
        server = WatchdogServer(
            dispatcher=dispatcher,
            socket_path=target_repo / ".smith" / "daemon.sock",
        )
        result = await server.run_agent("status", {})
        assert result == {"active_count": 0, "impl_count": 0, "fixer_count": 0}

    @pytest.mark.asyncio
    async def test_unknown_agent_raises(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        store = StateStore(target_repo)
        store.save_config(config)
        dispatcher = Dispatcher(config=config, store=store, spawner=FakeWorkerSpawner())
        server = WatchdogServer(
            dispatcher=dispatcher,
            socket_path=target_repo / ".smith" / "daemon.sock",
        )
        with pytest.raises(KeyError, match="unknown agent"):
            await server.run_agent("not-a-real-agent", {})
