"""Pure-function policy engine for the watchdog daemon.

Every dispatch decision (cap, round-cap, kill-switch, in-flight) is a
pure function returning a typed Decision union. No I/O, no LLM calls.
The dispatcher (Phase 2) executes whatever the policy returns.

This is where the 'code, not prose' thesis pays off most directly:
- Caps are arithmetic on typed state
- Round-cap escalation is a comparison + a string render
- The Decision union is exhaustive, so the dispatcher's match
  statement is checked by pyright
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from smith_acp.protocol import ImplementTicketInput
from smith_acp.state import ActiveSmiths, WatchdogConfig
from smith_acp.watchdog.decision import Decision
from smith_acp.watchdog.dispatch import Dispatch
from smith_acp.watchdog.skip import Skip


def evaluate_jira_candidates(
    candidates: Sequence[str],
    active: ActiveSmiths,
    config: WatchdogConfig,
    watchdog_mode: Literal["full", "pr-only"],
    stop_active: bool,
) -> Decision:
    """Decide what to do when the JIRA poller surfaces candidate ticket keys.

    Order of checks:
      1. Kill switch (stop_active)
      2. Mode gate (pr-only ignores JIRA notifications)
      3. Cap arithmetic (max_concurrent_impl_smiths)
      4. Pick first candidate not already in flight
    """
    if stop_active:
        return Skip(reason="stopped")

    if watchdog_mode == "pr-only":
        return Skip(reason="pr-only mode")

    impl_count = active.count(role="impl")
    if impl_count >= config.max_concurrent_impl_smiths:
        return Skip(reason=f"impl cap {impl_count}/{config.max_concurrent_impl_smiths}")

    for ticket in candidates:
        if not active.has_subject(ticket):
            return Dispatch(
                role="impl",
                subject=ticket,
                smith_name=f"smith-impl-{ticket}",
                worker_input=_build_impl_input(ticket, config),
            )

    if not candidates:
        return Skip(reason="no candidates")
    return Skip(reason="all candidates already in flight")


def _build_impl_input(ticket_key: str, config: WatchdogConfig) -> ImplementTicketInput:
    """Build the worker input given a ticket key.

    Branch and worktree are placeholders that the dispatcher overrides
    before spawning — the daemon computes them at dispatch time, not in
    policy. The placeholder keeps Dispatch.worker_input typed without
    requiring policy to know branch-naming rules.
    """
    return ImplementTicketInput(
        ticket_key=ticket_key,
        target_repo=config.target_repo,
        branch=f"task/{ticket_key.lower()}-PLACEHOLDER",
        worktree=config.target_repo / ".smith" / "worktrees" / ticket_key.lower(),
    )
