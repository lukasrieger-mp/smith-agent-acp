"""gate_impl — invoke superpowers:subagent-driven-development, then Anderson diff-mode loop."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import AndersonInput, DiffReviewInput
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.revise_artifact import ReviseArtifactFn
from smith_acp.services.smith_impl.worktree_baseliner import WorktreeBaseliner
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.skill_runner import SkillRunner


async def gate_impl(
    *,
    plan_path: Path,
    target_repo: Path,
    worktree: Path,
    confident: bool,
    skill_runner: SkillRunner,
    anderson_factory: AndersonFactory,
    reviser: ReviseArtifactFn,
    baseliner: WorktreeBaseliner,
) -> None:
    """Execute the plan via subagent-driven-development; Anderson reviews the diff."""
    await skill_runner.invoke_skill(
        name="superpowers:subagent-driven-development",
        input={"plan": plan_path.read_text(), "confident": confident},
    )
    git_range = await baseliner.derive_git_range(worktree=worktree)

    def build_input(round_num: int) -> AndersonInput:
        return DiffReviewInput(
            mode="diff",
            git_range=git_range,
            target_repo=target_repo,
            worktree=worktree,
            round=round_num,
        )

    # The impl gate's "artifact" is the worktree; we pass plan_path to satisfy
    # gate_with_anderson_loop's revise contract (the reviser doesn't actually
    # edit it for diff mode — Phase 5.x will revise code via a separate edit).
    await gate_with_anderson_loop(
        gate_name="impl",
        artifact_path=plan_path,
        build_input=build_input,
        anderson_factory=anderson_factory,
        reviser=reviser,
    )
