"""smith_fixer_run — top-level orchestrator for one fix round (holistic).

Workflow:
  1. ONE Smith agentic session — classify + edit all threads holistically.
     Smith runs ``./quality-check.sh`` inside the session and iterates
     until clean; the orchestrator does not re-verify.
  2. ONE Anderson agentic session — review Smith's report against the
     worktree adversarially.
  3. If Anderson disagreed with any dismissals (``disagree-must-fix``),
     ONE more Smith session for those edits (same in-session quality
     gate).
  4. Single ``git push`` if any fixes happened.
  5. ``decide_outcome(fix_count, dismiss_count, push_succeeded)`` → typed
     ``FixerOutcome``.

Cap counts and outcome accounting derive from Anderson's verdict, not
Smith's report — drift-proof outcome accounting on top of holistic
judgment.
"""
from __future__ import annotations

from collections.abc import Sequence

from smith_acp.protocol import (
    FixerOutcome,
    FixerReviewInput,
    FixerReviewOutput,
    FixPrRoundInput,
    ThreadEscalation,
)
from smith_acp.services.smith_fixer.git_pusher import GitPusher
from smith_acp.services.smith_fixer.outcome import decide_outcome
from smith_acp.services.smith_fixer.pr_review_handler import (
    run_smith_overrule_fix,
    run_smith_pr_review,
)
from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient


async def smith_fixer_run(
    *,
    input: FixPrRoundInput,
    llm: LlmClient,
    threads: Sequence[ReviewThread],
    anderson_factory: AndersonFactory,
    pusher: GitPusher,
) -> FixerOutcome:
    """Run one fix round holistically. Returns the typed outcome."""
    if not threads:
        return FixerOutcome(result="degenerate")

    report = await run_smith_pr_review(
        threads=threads, worktree=input.worktree, llm=llm,
    )

    anderson_output = await anderson_factory.invoke(FixerReviewInput(
        mode="fixer-review",
        pr_number=input.pr_number,
        smith_report=report,
        target_repo=input.target_repo,
        worktree=input.worktree,
    ))
    assert isinstance(anderson_output, FixerReviewOutput)

    fix_count = 0
    dismiss_count = 0
    escalations: list[ThreadEscalation] = []
    threads_by_id = {t.thread_id: t for t in threads}
    overruled_threads: list[ReviewThread] = []

    for v in anderson_output.thread_validations:
        match v.decision:
            case "agree-fix":
                fix_count += 1
            case "agree-dismiss":
                dismiss_count += 1
            case "disagree-must-fix":
                if v.thread_id in threads_by_id:
                    overruled_threads.append(threads_by_id[v.thread_id])
                else:
                    dismiss_count += 1
                    escalations.append(ThreadEscalation(
                        thread_id=v.thread_id,
                        reason=(
                            "Anderson returned disagree-must-fix for an "
                            f"unknown thread_id: {v.reason}"
                        ),
                    ))
            case "escalate":
                dismiss_count += 1
                escalations.append(ThreadEscalation(
                    thread_id=v.thread_id, reason=v.reason,
                ))

    if overruled_threads:
        await run_smith_overrule_fix(
            threads_to_fix=overruled_threads,
            worktree=input.worktree,
            llm=llm,
        )
        fix_count += len(overruled_threads)

    push_succeeded = True
    push_error: str | None = None
    if fix_count > 0:
        push_outcome = await pusher.push(
            worktree=input.worktree, branch=input.branch,
        )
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
