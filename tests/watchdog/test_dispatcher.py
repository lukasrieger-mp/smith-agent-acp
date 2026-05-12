"""Tests for the dispatcher — policy → spawn → state update."""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from smith_acp.protocol import (
    FixerOutcome,
    ImplementTicketOutcome,
)
from smith_acp.state import (
    ActiveSmithPair,
    ActiveSmiths,
    StateStore,
    WatchdogConfig,
)
from smith_acp.watchdog.dispatcher import Dispatcher
from smith_acp.watchdog.worker_spawner import FakeWorkerSpawner


@pytest.fixture
def target_repo(tmp_path: Path) -> Path:
    (tmp_path / ".smith").mkdir()
    return tmp_path


@pytest.fixture
def config(target_repo: Path) -> WatchdogConfig:
    return WatchdogConfig(target_repo=target_repo, jira_project_key="APP")


class TestDispatcherImplFlow:
    @pytest.mark.asyncio
    async def test_run_implement_dispatches_via_spawner_and_records_state(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        store = StateStore(target_repo)
        store.save_config(config)

        spawner = FakeWorkerSpawner()
        canned = ImplementTicketOutcome(
            result="success",
            pr_url="https://github.com/x/y/pull/1",
        )
        spawner.register("smith-impl", lambda _input: canned)

        dispatcher = Dispatcher(config=config, store=store, spawner=spawner)
        outcome = await dispatcher.run_implement(ticket_key="APP-1234")

        assert outcome == canned
        assert len(spawner.calls) == 1
        assert spawner.calls[0].role == "smith-impl"

        # active_smiths is empty (added on spawn, removed on outcome)
        loaded = store.load_active_smiths()
        assert loaded.count() == 0


class TestDispatcherCapEnforcement:
    @pytest.mark.asyncio
    async def test_refuses_when_impl_cap_hit(self, target_repo: Path) -> None:
        cfg = WatchdogConfig(
            target_repo=target_repo,
            jira_project_key="APP",
            max_concurrent_impl_smiths=1,
        )
        store = StateStore(target_repo)
        store.save_config(cfg)

        active = ActiveSmiths()
        active.add(ActiveSmithPair(
            smith_name="smith-impl-APP-9",
            role="impl",
            subject="APP-9",
            run_id="r9",
            started_at=datetime(2026, 5, 12, tzinfo=UTC),
        ))
        store.save_active_smiths(active)

        spawner = FakeWorkerSpawner()
        dispatcher = Dispatcher(config=cfg, store=store, spawner=spawner)

        with pytest.raises(RuntimeError, match="cap"):
            await dispatcher.run_implement(ticket_key="APP-1234")

        assert len(spawner.calls) == 0


class TestDispatcherFixerFlow:
    @pytest.mark.asyncio
    async def test_run_fix_pr_dispatches_via_spawner(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        store = StateStore(target_repo)
        store.save_config(config)

        spawner = FakeWorkerSpawner()
        canned = FixerOutcome(result="converged", dismiss_count=2)
        spawner.register("smith-fixer", lambda _input: canned)

        dispatcher = Dispatcher(config=config, store=store, spawner=spawner)
        outcome = await dispatcher.run_fix_pr(pr_number=891, branch="task/x")

        assert outcome == canned
        assert len(spawner.calls) == 1
        assert spawner.calls[0].role == "smith-fixer"

    @pytest.mark.asyncio
    async def test_run_fix_pr_updates_round_counter(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        store = StateStore(target_repo)
        store.save_config(config)

        spawner = FakeWorkerSpawner()
        spawner.register(
            "smith-fixer",
            lambda _: FixerOutcome(result="continuing", fix_count=2, dismiss_count=1),
        )

        dispatcher = Dispatcher(config=config, store=store, spawner=spawner)
        await dispatcher.run_fix_pr(pr_number=891, branch="task/x")

        rounds = store.load_pr_fix_round(891)
        assert rounds is not None
        assert rounds.rounds == 1
        assert rounds.fix_total == 2
        assert rounds.dismiss_total == 1
        assert rounds.augment_trigger_count == 1   # continuing → +1
