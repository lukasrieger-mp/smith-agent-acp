"""gate_with_anderson_loop — runs Anderson review rounds against an artifact.

Pure helper used by all three gates (spec/plan/impl). Caller supplies:
  - a builder taking round_num → AndersonInput
  - the anderson factory invoker
  - a revise callback (Phase 5.x: real LLM call)

Returns the (possibly revised) artifact when converged. Raises GateStuckError
if round 3 still has high-severity findings.

The round-cap of 3 is encoded here, not in a prompt — drift-proof.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from smith_acp.protocol import AndersonInput, ReviewFindings
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.services.smith_impl.revise_artifact import ReviseArtifactFn
from smith_acp.shared.anderson_factory import AndersonFactory

_MAX_ROUNDS = 3


async def gate_with_anderson_loop(
    *,
    gate_name: str,
    artifact_path: Path,
    build_input: Callable[[int], AndersonInput],
    anderson_factory: AndersonFactory,
    reviser: ReviseArtifactFn,
) -> Path:
    """Run up to 3 review rounds; revise between rounds. Raise on no convergence."""
    for round_num in range(1, _MAX_ROUNDS + 1):
        result = await anderson_factory.invoke(build_input(round_num))
        if not isinstance(result, ReviewFindings):
            raise GateStuckError(
                gate=gate_name,
                rounds=round_num,
                reason=f"unexpected non-review output from anderson: {type(result).__name__}",
            )
        high_sev = [f for f in result.findings if f.severity == "high"]
        if not high_sev:
            return artifact_path
        if round_num == _MAX_ROUNDS:
            raise GateStuckError(
                gate=gate_name,
                rounds=round_num,
                reason=(
                    f"{len(high_sev)} high-severity finding(s) remain"
                    f" after {_MAX_ROUNDS} rounds"
                ),
            )
        await reviser.revise(
            artifact_path=artifact_path,
            findings=result.findings,
            round_num=round_num,
        )
    raise AssertionError("loop fell through")
