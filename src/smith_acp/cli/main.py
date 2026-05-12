"""The `smith` CLI entrypoint."""
from __future__ import annotations

import typer

from smith_acp.cli.inspect_commands import (
    agents as _agents,
)
from smith_acp.cli.inspect_commands import (
    config_app,
)
from smith_acp.cli.inspect_commands import (
    doctor as _doctor,
)
from smith_acp.cli.inspect_commands import (
    list_active as _list_active,
)
from smith_acp.cli.inspect_commands import (
    logs as _logs,
)
from smith_acp.cli.run_commands import abort, fix, implement
from smith_acp.cli.watchdog_commands import watchdog_app

app = typer.Typer(
    name="smith",
    help="Smith Agent — autonomous JIRA-to-PR implementation. ACP-based rebuild.",
    no_args_is_help=True,
)
app.add_typer(watchdog_app, name="watchdog")

app.command(name="implement")(implement)
app.command(name="fix")(fix)
app.command(name="abort")(abort)

app.command(name="list-active")(_list_active)
app.command(name="logs")(_logs)
app.command(name="agents")(_agents)
app.command(name="doctor")(_doctor)
app.add_typer(config_app, name="config")


if __name__ == "__main__":
    app()
