"""decide_outcome — 4-way fixer outcome matrix.

| fix_count | push_succeeded     | dismiss_count | result      |
|-----------|--------------------|---------------|-------------|
| 0         | n/a                | > 0           | converged   |
| > 0       | true               | any           | continuing  |
| > 0       | false              | any           | stuck       |
| 0         | n/a                | 0             | degenerate  |
"""
from __future__ import annotations

from typing import Literal

FixerResult = Literal["converged", "continuing", "stuck", "degenerate"]


def decide_outcome(
    *,
    fix_count: int,
    dismiss_count: int,
    push_succeeded: bool,
) -> FixerResult:
    """Return the fixer's typed outcome result."""
    if fix_count == 0:
        if dismiss_count > 0:
            return "converged"
        return "degenerate"
    if push_succeeded:
        return "continuing"
    return "stuck"
