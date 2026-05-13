"""smith-impl worker handler.

Two layers:
  - run_smith_impl(input, deps): pure orchestration (testable directly)
  - register_smith_impl(server): acp-sdk agent registration that
    deserializes the ACP message, calls run_smith_impl, serializes
    the outcome.
"""
from __future__ import annotations

from acp_sdk.models import Message, MessagePart
from acp_sdk.server import Server

from smith_acp.protocol import ImplementTicketInput, ImplementTicketOutcome
from smith_acp.services.smith_impl.run import smith_impl_run
from smith_acp.state import StateStore
from smith_acp.worker.deps import SmithImplDeps, build_smith_impl_deps


async def run_smith_impl(
    *,
    input: ImplementTicketInput,
    deps: SmithImplDeps,
) -> ImplementTicketOutcome:
    """Orchestrate one smith-impl run. No ACP transport concerns here."""
    return await smith_impl_run(
        input=input,
        llm=deps.llm,
        anderson_factory=deps.anderson_factory,
        claimer=deps.claimer,
        pr_opener=deps.pr_opener,
        baseliner=deps.baseliner,
    )


def register_smith_impl(server: Server) -> None:
    """Register the smith-impl agent on the ACP server."""

    @server.agent(name="smith-impl")  # pyright: ignore[reportUntypedFunctionDecorator]
    async def smith_impl_agent(input: list[Message]) -> Message:  # pyright: ignore[reportUnusedFunction]
        raw = input[0].parts[0].content or ""
        typed_input = ImplementTicketInput.model_validate_json(raw)
        config = StateStore(typed_input.target_repo).load_config()
        deps = build_smith_impl_deps(config)
        outcome = await run_smith_impl(input=typed_input, deps=deps)
        return Message(
            role="agent",
            parts=[MessagePart(content=outcome.model_dump_json())],
        )
