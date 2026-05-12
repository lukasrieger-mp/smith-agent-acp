"""The `smith` CLI entrypoint. Phase 0+1 scope: empty Typer app.

Real commands (`watchdog start`, `implement`, etc.) land in Phase 2
once the daemon and ACP client integration exist.
"""
from __future__ import annotations

import typer

app = typer.Typer(
    name="smith",
    help="Smith Agent — autonomous JIRA-to-PR implementation. ACP-based rebuild.",
    no_args_is_help=True,
)


@app.callback()
def _main() -> None:  # pyright: ignore[reportUnusedFunction]
    """Smith Agent — autonomous JIRA-to-PR implementation. ACP-based rebuild.

    Commands land in Phase 2 once the daemon and ACP client integration exist.
    """


if __name__ == "__main__":
    app()
