"""gate_with_anderson_loop — drives a per-round agentic gate session.

Each round:
  1. session_fn(prior_findings, round_num, prior_artifact) → Path | None
  2. anderson_factory.invoke(build_review_input(round_num)) → ReviewFindings
  3. if no high-severity findings: return the artifact
  4. otherwise, carry findings into the next round

The round-cap of 3 and the convergence rule (no high-severity findings)
live here — drift-proof.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

from smith_acp.protocol import AndersonInput, Finding, ReviewFindings
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.shared.anderson_factory import AndersonFactory

_MAX_ROUNDS = 3

SessionFn = Callable[
    [list[Finding] | None, int, Path | None],
    Awaitable[Path | None],
]
BuildReviewInput = Callable[[int], AndersonInput]


async def gate_with_anderson_loop(
    *,
    gate_name: str,
    session_fn: SessionFn,
    build_review_input: BuildReviewInput,
    anderson_factory: AndersonFactory,
) -> Path | None:
    """Run up to 3 (session → Anderson) rounds. Raise on no convergence."""
    findings: list[Finding] | None = None
    artifact: Path | None = None
    for round_num in range(1, _MAX_ROUNDS + 1):
        artifact = await session_fn(findings, round_num, artifact)
        result = await anderson_factory.invoke(build_review_input(round_num))
        if not isinstance(result, ReviewFindings):
            raise GateStuckError(
                gate=gate_name,
                rounds=round_num,
                reason=(
                    f"unexpected non-review output from anderson: "
                    f"{type(result).__name__}"
                ),
            )
        high_sev = [f for f in result.findings if f.severity == "high"]
        if not high_sev:
            return artifact
        if round_num == _MAX_ROUNDS:
            raise GateStuckError(
                gate=gate_name,
                rounds=round_num,
                reason=(
                    f"{len(high_sev)} high-severity finding(s) remain"
                    f" after {_MAX_ROUNDS} rounds"
                ),
            )
        findings = result.findings
    raise AssertionError("loop fell through")
