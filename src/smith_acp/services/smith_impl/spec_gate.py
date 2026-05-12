"""gate_spec — invoke superpowers:brainstorming, then Anderson spec-mode loop."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import AndersonInput, SpecReviewInput
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.revise_artifact import ReviseArtifactFn
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.skill_runner import SkillRunner


async def gate_spec(
    *,
    brief_path: Path,
    target_repo: Path,
    skill_runner: SkillRunner,
    anderson_factory: AndersonFactory,
    reviser: ReviseArtifactFn,
) -> Path:
    """Produce a converged spec markdown artifact."""
    spec_path = await skill_runner.invoke_skill(
        name="superpowers:brainstorming",
        input={"brief": brief_path.read_text()},
    )

    def build_input(round_num: int) -> AndersonInput:
        return SpecReviewInput(
            mode="spec",
            artifact_path=spec_path,
            target_repo=target_repo,
            round=round_num,
        )

    return await gate_with_anderson_loop(
        gate_name="spec",
        artifact_path=spec_path,
        build_input=build_input,
        anderson_factory=anderson_factory,
        reviser=reviser,
    )
