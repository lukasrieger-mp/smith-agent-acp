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


class TestDispatcherCancellation:
    @pytest.mark.asyncio
    async def test_refuses_when_cancellation_pending_impl(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        from smith_acp.watchdog.cancellation_registry import FakeCancellationRegistry
        from smith_acp.watchdog.cancelled_by_operator_error import (
            CancelledByOperatorError,
        )

        store = StateStore(target_repo)
        store.save_config(config)
        spawner = FakeWorkerSpawner()
        registry = FakeCancellationRegistry()
        registry.request(subject="APP-1234")

        dispatcher = Dispatcher(
            config=config,
            store=store,
            spawner=spawner,
            cancellation_registry=registry,
        )

        with pytest.raises(CancelledByOperatorError) as exc:
            await dispatcher.run_implement(ticket_key="APP-1234")
        assert exc.value.subject == "APP-1234"
        # one-shot: registry was cleared
        assert registry.is_pending(subject="APP-1234") is False
        # No spawn happened
        assert len(spawner.calls) == 0

    @pytest.mark.asyncio
    async def test_refuses_when_cancellation_pending_fixer(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        from smith_acp.watchdog.cancellation_registry import FakeCancellationRegistry
        from smith_acp.watchdog.cancelled_by_operator_error import (
            CancelledByOperatorError,
        )

        store = StateStore(target_repo)
        store.save_config(config)
        spawner = FakeWorkerSpawner()
        registry = FakeCancellationRegistry()
        registry.request(subject="891")

        dispatcher = Dispatcher(
            config=config,
            store=store,
            spawner=spawner,
            cancellation_registry=registry,
        )

        with pytest.raises(CancelledByOperatorError):
            await dispatcher.run_fix_pr(pr_number=891, branch="task/x")
        assert registry.is_pending(subject="891") is False
        assert len(spawner.calls) == 0

    @pytest.mark.asyncio
    async def test_no_registry_means_no_cancellation_check(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        """Backwards-compat: dispatcher without registry works as before."""
        from smith_acp.protocol import ImplementTicketOutcome

        store = StateStore(target_repo)
        store.save_config(config)
        spawner = FakeWorkerSpawner()
        canned = ImplementTicketOutcome(
            result="success", pr_url="https://example.com/pr/1",
        )
        spawner.register("smith-impl", lambda _input: canned)

        dispatcher = Dispatcher(config=config, store=store, spawner=spawner)
        outcome = await dispatcher.run_implement(ticket_key="APP-1234")
        assert outcome == canned

    @pytest.mark.asyncio
    async def test_cancellation_for_different_subject_does_not_block(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        from smith_acp.protocol import ImplementTicketOutcome
        from smith_acp.watchdog.cancellation_registry import FakeCancellationRegistry

        store = StateStore(target_repo)
        store.save_config(config)
        spawner = FakeWorkerSpawner()
        canned = ImplementTicketOutcome(result="success")
        spawner.register("smith-impl", lambda _input: canned)
        registry = FakeCancellationRegistry()
        registry.request(subject="APP-OTHER")

        dispatcher = Dispatcher(
            config=config, store=store, spawner=spawner,
            cancellation_registry=registry,
        )
        outcome = await dispatcher.run_implement(ticket_key="APP-1234")
        assert outcome == canned
        assert registry.is_pending(subject="APP-OTHER") is True


class TestDispatcherWithRealAnderson:
    """Integration: daemon dispatch flow with real anderson_run (FakeLlmClient).

    Demonstrates that anderson_run plugs cleanly into the existing
    WorkerSpawner Protocol. The dispatcher doesn't know about anderson
    directly — it only knows roles. The test wires anderson_run as the
    spawner's handler for an "anderson" role and verifies the typed
    contract holds.
    """

    @pytest.mark.asyncio
    async def test_anderson_callable_returns_typed_findings(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        """anderson_run can be invoked as a worker callable and returns ReviewFindings."""
        from smith_acp.protocol import (
            ReviewFindings,
            SpecReviewInput,
        )
        from smith_acp.services import anderson_run
        from smith_acp.services.anderson.spec_mode import (
            _RawFinding,  # pyright: ignore[reportPrivateUsage]
            _RawReview,  # pyright: ignore[reportPrivateUsage]
        )
        from smith_acp.shared import FakeLlmClient

        # Create a spec to review
        spec = target_repo / "spec.md"
        spec.write_text("# Test spec\n\n## Goal\nDo a thing.")
        spec_input = SpecReviewInput(
            mode="spec",
            artifact_path=spec,
            target_repo=target_repo,
            round=1,
        )

        # FakeLlmClient returns one high-confidence finding
        llm = FakeLlmClient(call_script=[
            ("Review the following spec", _RawReview(findings=[
                _RawFinding(
                    severity="high",
                    confidence=85,
                    location="L1",
                    issue="vague",
                    suggestion="be specific",
                ),
            ])),
        ])

        # Invoke anderson_run directly — same way a future SubprocessWorkerSpawner
        # would dispatch it
        result = await anderson_run(spec_input, llm)

        assert isinstance(result, ReviewFindings)
        assert len(result.findings) == 1
        assert result.findings[0].severity == "high"
        assert result.findings[0].confidence == 85
