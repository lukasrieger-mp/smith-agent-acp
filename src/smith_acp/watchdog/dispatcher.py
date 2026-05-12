"""Dispatcher — connects ACP run input → policy → spawn → state update.

The dispatcher is the daemon's brain. It receives typed run requests
(from the ACP server, which received them from a CLI client),
consults the policy engine, spawns a worker via WorkerSpawner if the
policy returned Dispatch, and applies state updates from the outcome.
"""
from __future__ import annotations

from datetime import UTC, datetime

from smith_acp.protocol import (
    FixerOutcome,
    FixPrRoundInput,
    ImplementTicketInput,
    ImplementTicketOutcome,
)
from smith_acp.state import (
    ActiveSmithPair,
    StateStore,
    WatchdogConfig,
)
from smith_acp.watchdog.cancellation_registry import CancellationRegistry
from smith_acp.watchdog.cancelled_by_operator_error import CancelledByOperatorError
from smith_acp.watchdog.dispatch import Dispatch
from smith_acp.watchdog.escalate import Escalate
from smith_acp.watchdog.policy import (
    apply_fixer_outcome,
    evaluate_jira_candidates,
    evaluate_pr_comments,
)
from smith_acp.watchdog.skip import Skip
from smith_acp.watchdog.worker_spawner import WorkerSpawner


class Dispatcher:
    """One per daemon. Holds typed dependencies."""

    def __init__(
        self,
        *,
        config: WatchdogConfig,
        store: StateStore,
        spawner: WorkerSpawner,
        cancellation_registry: CancellationRegistry | None = None,
    ) -> None:
        self._config = config
        self._store = store
        self._spawner = spawner
        self._cancellation_registry = cancellation_registry

    @property
    def store(self) -> StateStore:
        """Public read-only access for status introspection."""
        return self._store

    async def run_implement(self, *, ticket_key: str) -> ImplementTicketOutcome:
        """Operator-driven impl dispatch."""
        if (
            self._cancellation_registry is not None
            and self._cancellation_registry.is_pending(subject=ticket_key)
        ):
            self._cancellation_registry.clear(subject=ticket_key)
            raise CancelledByOperatorError(subject=ticket_key)
        decision = evaluate_jira_candidates(
            candidates=[ticket_key],
            active=self._store.load_active_smiths(),
            config=self._config,
            watchdog_mode="full",
            stop_active=False,
        )
        match decision:
            case Skip():
                raise RuntimeError(f"dispatch refused: {decision.reason}")
            case Escalate():
                raise RuntimeError("unexpected escalation on impl dispatch")
            case Dispatch():
                return await self._dispatch_impl(decision)

    async def run_fix_pr(self, *, pr_number: int, branch: str) -> FixerOutcome:
        """Operator-driven fixer dispatch."""
        subject = str(pr_number)
        if (
            self._cancellation_registry is not None
            and self._cancellation_registry.is_pending(subject=subject)
        ):
            self._cancellation_registry.clear(subject=subject)
            raise CancelledByOperatorError(subject=subject)
        decision = evaluate_pr_comments(
            pr_number=pr_number,
            branch=branch,
            active=self._store.load_active_smiths(),
            rounds=self._store.load_pr_fix_round(pr_number),
            config=self._config,
            stop_active=False,
        )
        match decision:
            case Skip():
                raise RuntimeError(f"dispatch refused: {decision.reason}")
            case Escalate():
                raise RuntimeError(f"round cap hit (pr={decision.pr_number})")
            case Dispatch():
                return await self._dispatch_fixer(decision)

    async def _dispatch_impl(self, decision: Dispatch) -> ImplementTicketOutcome:
        assert isinstance(decision.worker_input, ImplementTicketInput)
        active = self._store.load_active_smiths()
        active.add(ActiveSmithPair(
            smith_name=decision.smith_name,
            role="impl",
            subject=decision.subject,
            run_id=decision.smith_name,
            started_at=datetime.now(UTC),
        ))
        self._store.save_active_smiths(active)

        try:
            result = await self._spawner.spawn(
                role="smith-impl",
                input=decision.worker_input,
            )
            assert isinstance(result, ImplementTicketOutcome)
            return result
        finally:
            active = self._store.load_active_smiths()
            active.remove_by_name(decision.smith_name)
            self._store.save_active_smiths(active)

    async def _dispatch_fixer(self, decision: Dispatch) -> FixerOutcome:
        assert isinstance(decision.worker_input, FixPrRoundInput)
        active = self._store.load_active_smiths()
        active.add(ActiveSmithPair(
            smith_name=decision.smith_name,
            role="fixer",
            subject=decision.subject,
            run_id=decision.smith_name,
            started_at=datetime.now(UTC),
        ))
        self._store.save_active_smiths(active)

        try:
            result = await self._spawner.spawn(
                role="smith-fixer",
                input=decision.worker_input,
            )
            assert isinstance(result, FixerOutcome)

            # Apply outcome to round counter
            pr_number = decision.worker_input.pr_number
            current = self._store.load_pr_fix_round(pr_number)
            updated = apply_fixer_outcome(
                current=current,
                outcome=result,
                pr_number=pr_number,
                now=datetime.now(UTC),
            )
            self._store.save_pr_fix_round(updated)

            return result
        finally:
            active = self._store.load_active_smiths()
            active.remove_by_name(decision.smith_name)
            self._store.save_active_smiths(active)
