"""The `smith` CLI entrypoint."""
from __future__ import annotations

import typer

from smith_acp.cli.watchdog_commands import watchdog_app

app = typer.Typer(
    name="smith",
    help="Smith Agent — autonomous JIRA-to-PR implementation. ACP-based rebuild.",
    no_args_is_help=True,
)
app.add_typer(watchdog_app, name="watchdog")


if __name__ == "__main__":
    app()
