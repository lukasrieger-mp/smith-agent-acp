"""gate_plan — drive run_plan_session through Anderson's review loop."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import AndersonInput, Finding, PlanReviewInput
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.plan_session import run_plan_session
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient


async def gate_plan(
    *,
    spec_path: Path,
    ticket_key: str,
    target_repo: Path,
    llm: LlmClient,
    anderson_factory: AndersonFactory,
) -> Path:
    """Produce a converged implementation plan."""
    captured: list[Path | None] = [None]

    async def session_fn(
        prior_findings: list[Finding] | None,
        round_num: int,
        prior_artifact: Path | None,
    ) -> Path:
        plan_path = await run_plan_session(
            spec_path=spec_path,
            ticket_key=ticket_key,
            target_repo=target_repo,
            prior_artifact_path=prior_artifact,
            prior_findings=prior_findings,
            round_num=round_num,
            llm=llm,
        )
        captured[0] = plan_path
        return plan_path

    def build_input(round_num: int) -> AndersonInput:
        artifact = captured[0] or spec_path.parent
        return PlanReviewInput(
            mode="plan",
            artifact_path=artifact,
            target_repo=target_repo,
            round=round_num,
        )

    result = await gate_with_anderson_loop(
        gate_name="plan",
        session_fn=session_fn,
        build_review_input=build_input,
        anderson_factory=anderson_factory,
    )
    assert result is not None, "plan_gate must return a Path"
    return result
