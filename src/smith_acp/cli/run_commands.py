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


def abort(
    subject: str = typer.Argument(
        ..., help="JIRA ticket key or PR number to cancel.",
    ),
    reason: str | None = typer.Option(
        None, "--reason", help="Optional reason for the cancellation.",
    ),
) -> None:
    """Request cancellation of a running pair.

    Writes a cancellation marker to .smith/state/cancellations/<subject>.json.
    The daemon's dispatcher checks the registry between pipeline steps and at
    dispatch time, refusing new work for the subject and exiting cleanly.
    """
    from smith_acp.watchdog.cancellation_registry import FileCancellationRegistry

    target = Path.cwd()
    registry = FileCancellationRegistry(target)
    req = registry.request(subject=subject, reason=reason)
    typer.echo(f"cancellation requested for {req.subject}")
    if req.reason:
        typer.echo(f"  reason: {req.reason}")
    typer.echo(f"  at: {req.requested_at.isoformat()}")
