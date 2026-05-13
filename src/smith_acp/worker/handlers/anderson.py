"""anderson worker handler — thin pass-through to anderson_run.

The ACP agent message body is the JSON of one AndersonInput variant
(spec/plan/diff/fixer-review). We use pydantic's discriminated union
parsing to deserialize, then call anderson_run.
"""
from __future__ import annotations

from acp_sdk.models import Message, MessagePart
from acp_sdk.server import Server
from pydantic import TypeAdapter

from smith_acp.protocol import AndersonInput, AndersonOutput
from smith_acp.services.anderson.run import anderson_run
from smith_acp.state import StateStore
from smith_acp.worker.deps import AndersonDeps, build_anderson_deps

_INPUT_ADAPTER: TypeAdapter[AndersonInput] = TypeAdapter(AndersonInput)


async def run_anderson(
    *,
    input: AndersonInput,
    deps: AndersonDeps,
) -> AndersonOutput:
    """Orchestrate one anderson run."""
    return await anderson_run(input, deps.llm)


def register_anderson(server: Server) -> None:
    @server.agent(name="anderson")  # pyright: ignore[reportUntypedFunctionDecorator]
    async def anderson_agent(input: list[Message]) -> Message:  # pyright: ignore[reportUnusedFunction]
        raw = input[0].parts[0].content or ""
        typed_input = _INPUT_ADAPTER.validate_json(raw)
        config = StateStore(typed_input.target_repo).load_config()
        deps = build_anderson_deps(config)
        outcome = await run_anderson(input=typed_input, deps=deps)
        return Message(
            role="agent",
            parts=[MessagePart(content=outcome.model_dump_json())],
        )
