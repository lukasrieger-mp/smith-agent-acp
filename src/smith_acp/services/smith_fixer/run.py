"""smith_fixer_run — top-level orchestrator for one fix round.

Workflow:
  1. For each thread: triage_classifier classifies action (fix / dismiss-*).
  2. For each dismissal proposal: invoke Anderson via anderson_factory.
     - drop → record as dismissal, count
     - hold → reclassify as fix
     - escalate → record escalation AND count as dismissal
  3. For each fix-class thread: fix_applier.apply().
     - on success: count fix
     - on failure: STUCK (early-return)
  4. If any fixes were applied: pusher.push().
     - on failure: STUCK
  5. decide_outcome(fix_count, dismiss_count, push_succeeded) → FixerOutcome

No I/O beyond what the injected dependencies do. Production wires the
Fake* implementations to real subprocess / gh / claude-agent-sdk in
Phase 4.x; Phase 4's responsibility ends at the orchestrator logic.
"""
from __future__ import annotations

from collections.abc import Sequence

from smith_acp.protocol import (
    FixerOutcome,
    FixPrRoundInput,
    ThreadEscalation,
    TriageDecision,
    TriageInput,
)
from smith_acp.services.smith_fixer.fix_applier import FixApplier
from smith_acp.services.smith_fixer.git_pusher import GitPusher
from smith_acp.services.smith_fixer.outcome import decide_outcome
from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.services.smith_fixer.triage_classifier import classify_thread
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient


async def smith_fixer_run(
    *,
    input: FixPrRoundInput,
    llm: LlmClient,
    threads: Sequence[ReviewThread],
    anderson_factory: AndersonFactory,
    fix_applier: FixApplier,
    pusher: GitPusher,
) -> FixerOutcome:
    """Run one fix round. Returns the typed outcome."""
    fix_count = 0
    dismiss_count = 0
    escalations: list[ThreadEscalation] = []
    threads_to_fix: list[ReviewThread] = []

    for thread in threads:
        classification = await classify_thread(thread=thread, llm=llm)

        if classification.action == "fix":
            threads_to_fix.append(thread)
            continue

        anderson_decision = await anderson_factory.invoke(TriageInput(
            mode="triage",
            thread_id=thread.thread_id,
            finding_summary=thread.body[:200],
            proposed_action=classification.action,
            smith_reasoning=classification.reasoning,
            target_repo=input.target_repo,
            worktree=input.worktree,
        ))
        # AndersonFactory.invoke returns AndersonOutput (the union); for a
        # TriageInput we always get a TriageDecision back. Narrow explicitly
        # so the match below typechecks against the discrete decision values.
        assert isinstance(anderson_decision, TriageDecision)

        match anderson_decision.decision:
            case "drop":
                dismiss_count += 1
            case "hold":
                threads_to_fix.append(thread)
            case "escalate":
                dismiss_count += 1
                escalations.append(ThreadEscalation(
                    thread_id=thread.thread_id,
                    reason=anderson_decision.reason,
                ))

    for thread in threads_to_fix:
        outcome = await fix_applier.apply(thread=thread, worktree=input.worktree)
        if not outcome.success:
            return FixerOutcome(
                result="stuck",
                reason=outcome.error_message or "fix application failed",
                fix_count=fix_count,
                dismiss_count=dismiss_count,
                escalations=escalations,
            )
        fix_count += 1

    push_succeeded = True
    push_error: str | None = None
    if fix_count > 0:
        push_outcome = await pusher.push(worktree=input.worktree, branch=input.branch)
        push_succeeded = push_outcome.success
        push_error = push_outcome.error_message

    result = decide_outcome(
        fix_count=fix_count,
        dismiss_count=dismiss_count,
        push_succeeded=push_succeeded,
    )

    reason: str | None = None
    if result == "stuck":
        reason = push_error or "push failed"

    return FixerOutcome(
        result=result,
        reason=reason,
        fix_count=fix_count,
        dismiss_count=dismiss_count,
        escalations=escalations,
    )
