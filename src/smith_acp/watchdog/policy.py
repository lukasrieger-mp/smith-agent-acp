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
from datetime import datetime
from typing import Literal

from smith_acp.protocol import FixerOutcome, FixPrRoundInput, ImplementTicketInput
from smith_acp.state import ActiveSmiths, PrFixRound, WatchdogConfig
from smith_acp.watchdog.decision import Decision
from smith_acp.watchdog.dispatch import Dispatch
from smith_acp.watchdog.escalate import Escalate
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


def evaluate_pr_comments(
    pr_number: int,
    branch: str,
    active: ActiveSmiths,
    rounds: PrFixRound | None,
    config: WatchdogConfig,
    stop_active: bool,
) -> Decision:
    """Decide what to do when the pr-comments poller reports new threads.

    Order of checks:
      1. Kill switch
      2. PR already in flight (single fixer per PR at a time)
      3. Cap arithmetic (max_concurrent_fixer_smiths)
      4. Round-cap escalation (rounds >= max_fix_rounds → Escalate)
      5. Dispatch a fixer pair
    """
    if stop_active:
        return Skip(reason="stopped")

    if active.has_subject(str(pr_number)):
        return Skip(reason=f"fixer already on this PR ({pr_number})")

    fixer_count = active.count(role="fixer")
    if fixer_count >= config.max_concurrent_fixer_smiths:
        return Skip(reason=f"fixer cap {fixer_count}/{config.max_concurrent_fixer_smiths}")

    current_rounds = rounds.rounds if rounds is not None else 0
    if current_rounds >= config.max_fix_rounds:
        return Escalate(
            pr_number=pr_number,
            summary_comment=_render_escalation_comment(pr_number, current_rounds, config),
        )

    return Dispatch(
        role="fixer",
        subject=str(pr_number),
        smith_name=f"smith-fixer-pr-{pr_number}",
        worker_input=FixPrRoundInput(
            pr_number=pr_number,
            branch=branch,
            target_repo=config.target_repo,
            worktree=config.target_repo / ".smith" / "worktrees" / f"pr-{pr_number}",
        ),
    )


def _render_escalation_comment(pr_number: int, rounds: int, config: WatchdogConfig) -> str:
    """Render the summary comment posted on round-cap escalation."""
    return (
        f"Smith fix loop reached {rounds} rounds without converging.\n\n"
        f"Current unresolved threads need human review.\n\n"
        f"To resume after human intervention, delete:\n"
        f"  {config.target_repo}/.smith/state/pr_fix_rounds/pr-{pr_number}.json"
    )


def apply_fixer_outcome(
    current: PrFixRound | None,
    outcome: FixerOutcome,
    pr_number: int,
    now: datetime,
) -> PrFixRound:
    """Pure transform: given current round state + a fresh outcome, return new round state.

    - rounds: always +1 (we ran a round)
    - fix_total, dismiss_total: accumulate from the outcome
    - augment_trigger_count: +1 only if outcome was 'continuing' (Augment re-triggered)
    - first_round_at: sticky on first call, preserved on subsequent calls
    - last_round_at: always set to `now`
    """
    base = current or PrFixRound(
        pr_number=pr_number,
        first_round_at=now,
        last_round_at=now,
    )
    triggered = 1 if outcome.result == "continuing" else 0
    return base.model_copy(update={
        "rounds": base.rounds + 1,
        "fix_total": base.fix_total + outcome.fix_count,
        "dismiss_total": base.dismiss_total + outcome.dismiss_count,
        "augment_trigger_count": base.augment_trigger_count + triggered,
        "last_round_at": now,
    })
