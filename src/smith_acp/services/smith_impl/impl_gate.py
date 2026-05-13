"""gate_impl — drive run_impl_session through Anderson's diff-review loop.

git_range is computed ONCE before the loop (the baseline doesn't shift
between revision rounds within the same worktree).
"""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import AndersonInput, DiffReviewInput, Finding
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.impl_session import run_impl_session
from smith_acp.services.smith_impl.worktree_baseliner import WorktreeBaseliner
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient


async def gate_impl(
    *,
    plan_path: Path,
    ticket_key: str,
    target_repo: Path,
    worktree: Path,
    confident: bool,
    llm: LlmClient,
    anderson_factory: AndersonFactory,
    baseliner: WorktreeBaseliner,
) -> None:
    """Implement the plan; Anderson reviews the diff; iterate up to 3 rounds."""
    git_range = await baseliner.derive_git_range(worktree=worktree)

    async def session_fn(
        prior_findings: list[Finding] | None,
        round_num: int,
        prior_artifact: Path | None,
    ) -> None:
        del prior_artifact   # impl gate has no separate artifact — worktree IS the artifact
        await run_impl_session(
            plan_path=plan_path,
            ticket_key=ticket_key,
            worktree=worktree,
            confident=confident,
            prior_findings=prior_findings,
            round_num=round_num,
            llm=llm,
        )
        return None

    def build_input(round_num: int) -> AndersonInput:
        return DiffReviewInput(
            mode="diff",
            git_range=git_range,
            target_repo=target_repo,
            worktree=worktree,
            round=round_num,
        )

    await gate_with_anderson_loop(
        gate_name="impl",
        session_fn=session_fn,
        build_review_input=build_input,
        anderson_factory=anderson_factory,
    )
