"""open_pr — pipeline step that delegates to the injected PrOpener."""
from __future__ import annotations

from pathlib import Path

from smith_acp.services.smith_impl.pr_opener import PrOpener, PrOpenOutcome


async def open_pr(
    *,
    ticket_key: str,
    branch: str,
    worktree: Path,
    spec_path: Path,
    plan_path: Path,
    opener: PrOpener,
    title: str,
    body: str,
) -> PrOpenOutcome:
    """Open the PR via the injected opener; return the outcome."""
    return await opener.open(
        ticket_key=ticket_key,
        branch=branch,
        worktree=worktree,
        spec_path=spec_path,
        plan_path=plan_path,
        title=title,
        body=body,
    )
