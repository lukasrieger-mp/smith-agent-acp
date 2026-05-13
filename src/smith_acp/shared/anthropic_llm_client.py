"""AnthropicLlmClient — production LlmClient wrapping claude-agent-sdk."""
from __future__ import annotations

import json
from pathlib import Path
from typing import TypeVar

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
    .call() / .run_agentic_session() routes through the Agent SDK.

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

    async def run_agentic_session(
        self,
        *,
        system: str,
        user: str,
        cwd: Path,
        output_type: type[T],
    ) -> T:
        """Run a full agentic session with tool/plugin access.

        The agent is given the full system prompt augmented with a schema
        instruction, then allowed to use all available tools and plugins.
        The LAST AssistantMessage text is parsed as the final JSON output.
        """
        schema_json = json.dumps(output_type.model_json_schema())
        full_system = (
            f"{system}\n\n"
            "When you have completed your work, output a single JSON object "
            "matching this schema as your final message. The JSON must be the "
            "LAST thing you write — no prose or commentary after it.\n\n"
            f"Schema:\n{schema_json}"
        )
        options = ClaudeAgentOptions(
            system_prompt=full_system,
            model=self.model,
            cwd=str(cwd),
            # tools and plugins unset → SDK defaults (all available)
        )

        last_assistant_text = ""
        async for message in claude_agent_sdk.query(prompt=user, options=options):
            if isinstance(message, AssistantMessage):
                text_blocks = [
                    b.text for b in message.content if isinstance(b, TextBlock)
                ]
                if text_blocks:
                    last_assistant_text = "".join(text_blocks)

        if not last_assistant_text:
            raise RuntimeError(
                "agentic session produced no final assistant text"
            )
        return output_type.model_validate_json(last_assistant_text)
