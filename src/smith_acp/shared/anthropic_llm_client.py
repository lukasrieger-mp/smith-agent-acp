"""AnthropicLlmClient — production LlmClient wrapping claude-agent-sdk."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeVar

import claude_agent_sdk
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    TextBlock,
)
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class AnthropicLlmClient:
    """Production LlmClient backed by claude-agent-sdk.

    Constructed once per worker process with the desired model. Each
    .call() / .invoke_skill() routes through the Agent SDK.

    Important: this class is NOT exercised against the real Anthropic
    API in unit tests. Workers that use it inject FakeLlmClient in
    their own tests. The .call() tests in test_anthropic_llm_client.py
    monkeypatch claude_agent_sdk.query at the package seam so no real
    CLI subprocess is spawned.
    """

    def __init__(self, model: str = "claude-opus-4-7") -> None:
        self.model = model

    async def call(
        self,
        *,
        system: str,
        user: str,
        output_type: type[T],
    ) -> T:
        """Make a typed structured-output call via the Agent SDK.

        Strategy (see docs/notes/claude-agent-sdk-api.md for the why):

        1. Append the pydantic schema + "respond with JSON only" instruction
           to the caller's system prompt — the SDK has no native JSON mode.
        2. Issue a single-turn query via claude_agent_sdk.query() with
           tools disabled (we want a pure text completion, no tool calls).
        3. Concatenate TextBlock.text across every AssistantMessage in
           the stream.
        4. Parse the concatenated text with output_type.model_validate_json.
           Malformed JSON or schema violations surface as
           pydantic.ValidationError to the caller.
        """
        schema_json = json.dumps(output_type.model_json_schema())
        full_system = (
            f"{system}\n\n"
            "Respond with a single JSON object matching this schema exactly. "
            "Do not include any prose, markdown fencing, or explanation — "
            "only the raw JSON.\n\n"
            f"Schema:\n{schema_json}"
        )

        options = ClaudeAgentOptions(
            system_prompt=full_system,
            model=self.model,
            tools=[],
        )

        text_parts: list[str] = []
        async for message in claude_agent_sdk.query(prompt=user, options=options):
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        text_parts.append(block.text)

        if not text_parts:
            raise RuntimeError(
                "claude-agent-sdk query produced no assistant text blocks; "
                "cannot parse structured output"
            )

        raw_text = "".join(text_parts)
        return output_type.model_validate_json(raw_text)

    async def invoke_skill(
        self,
        *,
        name: str,
        input: dict[str, Any],
    ) -> Path:
        """Invoke a superpowers skill via the Agent SDK plugin loader.

        Phase 2 ships this method as a stub raising NotImplementedError —
        wiring lands in Phase 5 when smith-impl first needs it.
        """
        raise NotImplementedError(
            "AnthropicLlmClient.invoke_skill wiring lands in Phase 5"
        )
