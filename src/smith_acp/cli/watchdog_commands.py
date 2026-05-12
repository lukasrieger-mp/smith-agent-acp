"""`smith watchdog` subcommands — start/stop/status/restart."""
from __future__ import annotations

from pathlib import Path

import typer

from smith_acp.watchdog.pid_file import PidFile
from smith_acp.watchdog.socket_discovery import find_daemon_socket

watchdog_app = typer.Typer(name="watchdog", help="Manage the smith daemon process.")


@watchdog_app.command("start")
def start(
    target: Path | None = typer.Option(  # noqa: B008
        None,
        "--target",
        help="Target repo path (defaults to cwd).",
    ),
    pr_only: bool = typer.Option(
        False,
        "--pr-only",
        help="Only react to PR notifications.",
    ),
    foreground: bool = typer.Option(
        False,
        "--foreground",
        help="Run in foreground.",
    ),
) -> None:
    """Launch the daemon for the target repo."""
    # pr_only/foreground are Phase 2.x — accepted now so the surface is stable.
    _ = (pr_only, foreground)

    repo = target or Path.cwd()
    pid = PidFile(repo / ".smith" / "daemon.pid")
    if pid.is_alive():
        typer.echo(f"daemon already running (pid={pid.read()})", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"daemon start: target={repo}")
    typer.echo("Phase 2: daemon forking deferred to Phase 2.x; use --foreground when implemented")


@watchdog_app.command("stop")
def stop(
    target: Path | None = typer.Option(None, "--target"),  # noqa: B008
) -> None:
    """Stop the running daemon."""
    repo = target or Path.cwd()
    pid = PidFile(repo / ".smith" / "daemon.pid")
    current = pid.read()
    if current is None or not pid.is_alive():
        typer.echo("no daemon running", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"would stop daemon pid={current}")
    typer.echo("Phase 2: signal handling deferred to Phase 2.x")


@watchdog_app.command("status")
def status(
    target: Path | None = typer.Option(None, "--target"),  # noqa: B008
) -> None:
    """Show daemon status."""
    repo = target or Path.cwd()
    sock = find_daemon_socket(start=repo)
    pid = PidFile(repo / ".smith" / "daemon.pid")
    if sock is None and not pid.is_alive():
        typer.echo("no daemon running")
        raise typer.Exit(code=1)
    typer.echo(f"daemon: pid={pid.read()} socket={sock}")


@watchdog_app.command("restart")
def restart() -> None:
    """Stop + start."""
    typer.echo("Phase 2: restart deferred to Phase 2.x", err=True)
    raise typer.Exit(code=1)
