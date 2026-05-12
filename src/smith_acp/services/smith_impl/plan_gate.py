"""gate_plan — invoke superpowers:writing-plans, then Anderson plan-mode loop."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import AndersonInput, PlanReviewInput
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.revise_artifact import ReviseArtifactFn
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.skill_runner import SkillRunner


async def gate_plan(
    *,
    spec_path: Path,
    target_repo: Path,
    skill_runner: SkillRunner,
    anderson_factory: AndersonFactory,
    reviser: ReviseArtifactFn,
) -> Path:
    """Produce a converged plan markdown artifact."""
    plan_path = await skill_runner.invoke_skill(
        name="superpowers:writing-plans",
        input={"spec": spec_path.read_text()},
    )

    def build_input(round_num: int) -> AndersonInput:
        return PlanReviewInput(
            mode="plan",
            artifact_path=plan_path,
            target_repo=target_repo,
            round=round_num,
        )

    return await gate_with_anderson_loop(
        gate_name="plan",
        artifact_path=plan_path,
        build_input=build_input,
        anderson_factory=anderson_factory,
        reviser=reviser,
    )
