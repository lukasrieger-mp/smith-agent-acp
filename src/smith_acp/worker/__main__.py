"""CLI entry-point — start an ACP server bound to UDS for one role.

Invoked by SubprocessWorkerSpawner as:
    python -m smith_acp.worker --role <name> --socket <path>

Constructs an acp_sdk.server.Server, registers the role's handler,
binds to the UDS. acp-sdk handles the ACP run lifecycle; the process
exits when serve() returns.
"""
from __future__ import annotations

import argparse
import asyncio

from acp_sdk.server import Server

from smith_acp.worker.handlers.anderson import register_anderson
from smith_acp.worker.handlers.smith_fixer import register_smith_fixer
from smith_acp.worker.handlers.smith_impl import register_smith_impl

_REGISTRARS = {
    "smith-impl": register_smith_impl,
    "smith-fixer": register_smith_fixer,
    "anderson": register_anderson,
}


async def _main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m smith_acp.worker",
        description="Smith-ACP worker entry-point.",
    )
    parser.add_argument(
        "--role", required=True, choices=list(_REGISTRARS),
        help="Worker role.",
    )
    parser.add_argument(
        "--socket", required=True,
        help="UDS path the ACP server will bind to.",
    )
    args = parser.parse_args()
    server = Server()
    _REGISTRARS[args.role](server)
    await server.serve(
        uds=args.socket,
        self_registration=False,
        configure_logger=False,
    )


def main() -> None:
    asyncio.run(_main())


if __name__ == "__main__":
    main()
