"""WatchdogServer — wraps the daemon's three ACP agents.

Phase 2 implements an acp-sdk-shaped interface (list_agents,
run_agent) without binding to a UDS yet. Phase 2.x replaces the
in-process run_agent with real acp-sdk.Server.run(uds=...) wiring.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from smith_acp.watchdog.dispatcher import Dispatcher

_Handler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


class WatchdogServer:
    """Declares the daemon's three ACP agents. Bridges JSON to typed Dispatcher calls."""

    def __init__(
        self,
        *,
        dispatcher: Dispatcher,
        socket_path: Path,
    ) -> None:
        self._dispatcher = dispatcher
        self._socket_path = socket_path
        self._agents: dict[str, _Handler] = {
            "implement-ticket": self._handle_implement_ticket,
            "fix-pr": self._handle_fix_pr,
            "status": self._handle_status,
        }

    def list_agents(self) -> list[str]:
        return list(self._agents.keys())

    async def run_agent(self, name: str, input: dict[str, Any]) -> dict[str, Any]:
        """Invoke an agent run by name. Returns the JSON-shaped output."""
        if name not in self._agents:
            raise KeyError(f"unknown agent {name!r}")
        return await self._agents[name](input)

    async def _handle_implement_ticket(self, input: dict[str, Any]) -> dict[str, Any]:
        outcome = await self._dispatcher.run_implement(
            ticket_key=input["ticket_key"],
        )
        return outcome.model_dump(mode="json")

    async def _handle_fix_pr(self, input: dict[str, Any]) -> dict[str, Any]:
        outcome = await self._dispatcher.run_fix_pr(
            pr_number=input["pr_number"],
            branch=input["branch"],
        )
        return outcome.model_dump(mode="json")

    async def _handle_status(self, _input: dict[str, Any]) -> dict[str, Any]:
        active = self._dispatcher.store.load_active_smiths()
        return {
            "active_count": active.count(),
            "impl_count": active.count(role="impl"),
            "fixer_count": active.count(role="fixer"),
        }
