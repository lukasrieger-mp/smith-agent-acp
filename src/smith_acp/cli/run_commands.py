"""`smith implement` / `fix` / `abort` — run commands.

Phase 2: in-process daemon flow. CLI constructs a Daemon with stub
workers, runs the requested ACP agent via the Dispatcher, prints the
outcome. Real subprocess-ACP transport lands in Phase 2.x.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import typer

from smith_acp.services.smith_fixer_stub import smith_fixer_stub
from smith_acp.services.smith_impl_stub import smith_impl_stub
from smith_acp.watchdog.daemon import Daemon
from smith_acp.watchdog.worker_spawner import FakeWorkerSpawner


async def _run_implement(target: Path, ticket_key: str) -> dict[str, Any]:
    spawner = FakeWorkerSpawner()
    spawner.register("smith-impl", smith_impl_stub)
    daemon = Daemon(target_repo=target, spawner=spawner)
    await daemon.start()
    try:
        assert daemon.dispatcher is not None
        outcome = await daemon.dispatcher.run_implement(ticket_key=ticket_key)
        return outcome.model_dump(mode="json")
    finally:
        await daemon.stop()


async def _run_fix(target: Path, pr_number: int, branch: str) -> dict[str, Any]:
    spawner = FakeWorkerSpawner()
    spawner.register("smith-fixer", smith_fixer_stub)
    daemon = Daemon(target_repo=target, spawner=spawner)
    await daemon.start()
    try:
        assert daemon.dispatcher is not None
        outcome = await daemon.dispatcher.run_fix_pr(pr_number=pr_number, branch=branch)
        return outcome.model_dump(mode="json")
    finally:
        await daemon.stop()


def implement(
    ticket: str = typer.Argument(..., help="JIRA ticket key, e.g. APP-1234"),
) -> None:
    """Dispatch an impl run for the ticket."""
    target = Path.cwd()
    outcome = asyncio.run(_run_implement(target, ticket))
    typer.echo(json.dumps(outcome, indent=2))


def fix(
    pr_number: int = typer.Argument(..., help="PR number"),
    branch: str = typer.Option(..., "--branch", help="Branch name"),
) -> None:
    """Dispatch a fixer round for the PR."""
    target = Path.cwd()
    outcome = asyncio.run(_run_fix(target, pr_number, branch))
    typer.echo(json.dumps(outcome, indent=2))


def abort(subject: str = typer.Argument(...)) -> None:
    """Abort a running pair (deferred to Phase 2.x)."""
    typer.echo(f"Phase 2: abort deferred to Phase 2.x; subject={subject}", err=True)
    raise typer.Exit(code=1)
