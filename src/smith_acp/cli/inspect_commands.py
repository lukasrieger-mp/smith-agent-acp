"""Inspect / introspection commands."""
from __future__ import annotations

import json
from pathlib import Path

import typer

from smith_acp.state import StateStore, WatchdogConfig

config_app = typer.Typer(name="config", help="Read/write WatchdogConfig.")


def list_active() -> None:
    """List currently active worker pairs."""
    target = Path.cwd()
    store = StateStore(target)
    active = store.load_active_smiths()
    if active.count() == 0:
        typer.echo("no active pairs")
        return
    typer.echo(f"{'SMITH':40s} {'ROLE':8s} {'SUBJECT':20s} {'RUN_ID':20s} STARTED")
    for p in active.pairs:
        typer.echo(
            f"{p.smith_name:40s} {p.role:8s} {p.subject:20s} "
            f"{p.run_id:20s} {p.started_at.isoformat()}"
        )


def logs(follow: bool = typer.Option(False, "--follow", "-f")) -> None:
    """Print the daemon log."""
    target = Path.cwd()
    log_path = target / ".smith" / "daemon.log"
    if not log_path.exists():
        typer.echo("no log file", err=True)
        raise typer.Exit(code=1)
    if not follow:
        typer.echo(log_path.read_text())
        return

    from smith_acp.cli.log_tail import tail_log

    try:
        for line in tail_log(log_path):
            typer.echo(line)
    except KeyboardInterrupt:
        return


def agents() -> None:
    """List the ACP agents the daemon would advertise."""
    typer.echo("Available ACP agents:")
    for name, desc in [
        ("implement-ticket", "Run smith-impl for one JIRA ticket"),
        ("fix-pr", "Run smith-fixer for one PR review round"),
        ("status", "Synchronous daemon status"),
    ]:
        typer.echo(f"  {name:20s} {desc}")


def doctor() -> None:
    """Pre-flight checks."""
    target = Path.cwd()
    issues: list[str] = []

    if not target.is_dir():
        issues.append(f"cwd {target} is not a directory")

    store = StateStore(target)
    try:
        store.load_config()
    except FileNotFoundError:
        issues.append(
            f"no daemon config at {target}/.smith/config.json "
            "(run 'config set' to create)"
        )
    except Exception as e:
        issues.append(f"config invalid: {e}")

    if issues:
        for i in issues:
            typer.echo(f"  x {i}", err=True)
        raise typer.Exit(code=1)
    typer.echo("ok")


@config_app.command("get")
def config_get(key: str) -> None:
    """Read a config key."""
    target = Path.cwd()
    store = StateStore(target)
    config = store.load_config()
    data = config.model_dump(mode="json")
    if key not in data:
        typer.echo(f"unknown key {key!r}", err=True)
        raise typer.Exit(code=1)
    typer.echo(json.dumps(data[key]))


@config_app.command("set")
def config_set(key: str, value: str) -> None:
    """Write a config key. The daemon must be restarted for changes to take effect."""
    target = Path.cwd()
    store = StateStore(target)
    config = store.load_config()
    data = config.model_dump(mode="json")
    if key not in data:
        typer.echo(f"unknown key {key!r}", err=True)
        raise typer.Exit(code=1)

    try:
        parsed: object = json.loads(value)
    except json.JSONDecodeError:
        parsed = value

    data[key] = parsed
    new_config = WatchdogConfig.model_validate(data)
    store.save_config(new_config)
    typer.echo(f"set {key}={parsed} (restart daemon to apply)")
