"""Render the "fix loop converged" summary comment for a PR."""
from __future__ import annotations


def render_convergence_summary(
    *,
    rounds: int,
    fix_total: int,
    dismiss_total: int,
) -> str:
    """Format the PR comment text emitted at convergence."""
    return (
        f"Smith fix loop converged after {rounds} round(s).\n\n"
        f"- Findings fixed: {fix_total}\n"
        f"- Findings dismissed with reasoning: {dismiss_total} "
        f"(see resolved review threads for justifications)\n\n"
        "The current code reflects Smith's and Anderson's final position on this PR. "
        "Ready for human review."
    )
