"""Tests for AnthropicLlmClient.

These verify the class CONSTRUCTS correctly, exposes the LlmClient
Protocol surface, and routes .call() through the claude-agent-sdk
``query`` seam. They do NOT call the real Anthropic API or spawn the
Claude Code CLI — the SDK entry point is monkeypatched at
``claude_agent_sdk.query``. See docs/notes/claude-agent-sdk-api.md
for the mocking strategy.
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import claude_agent_sdk
import pytest
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    Message,
    TextBlock,
)
from pydantic import BaseModel, ValidationError

from smith_acp.shared import AnthropicLlmClient, LlmClient


class _ExampleOutput(BaseModel):
    summary: str
    confidence: int


class TestAnthropicLlmClient:
    def test_constructs(self) -> None:
        client = AnthropicLlmClient(model="claude-opus-4-7")
        assert client.model == "claude-opus-4-7"

    def test_satisfies_llm_client_protocol(self) -> None:
        client = AnthropicLlmClient(model="claude-opus-4-7")
        _typed: LlmClient = client
        assert _typed is client

    def test_default_model_is_opus_4_7(self) -> None:
        client = AnthropicLlmClient()
        assert client.model == "claude-opus-4-7"

    @pytest.mark.asyncio
    async def test_call_returns_typed_output(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        async def fake_query(
            *,
            prompt: str,
            options: ClaudeAgentOptions | None = None,
            transport: Any = None,
        ) -> AsyncIterator[Message]:
            yield AssistantMessage(
                content=[TextBlock(text='{"summary": "ok", "confidence": 90}')],
                model="claude-opus-4-7",
            )

        monkeypatch.setattr(claude_agent_sdk, "query", fake_query)

        client = AnthropicLlmClient()
        result = await client.call(
            system="sys", user="usr", output_type=_ExampleOutput
        )
        assert result == _ExampleOutput(summary="ok", confidence=90)

    @pytest.mark.asyncio
    async def test_call_concatenates_text_blocks_across_messages(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """JSON split across multiple TextBlocks / AssistantMessages still parses."""

        async def fake_query(
            *,
            prompt: str,
            options: ClaudeAgentOptions | None = None,
            transport: Any = None,
        ) -> AsyncIterator[Message]:
            yield AssistantMessage(
                content=[TextBlock(text='{"summary": "split'), TextBlock(text='", ')],
                model="claude-opus-4-7",
            )
            yield AssistantMessage(
                content=[TextBlock(text='"confidence": 42}')],
                model="claude-opus-4-7",
            )

        monkeypatch.setattr(claude_agent_sdk, "query", fake_query)

        client = AnthropicLlmClient()
        result = await client.call(
            system="sys", user="usr", output_type=_ExampleOutput
        )
        assert result == _ExampleOutput(summary="split", confidence=42)

    @pytest.mark.asyncio
    async def test_call_passes_system_and_user_prompts_to_sdk(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        captured: dict[str, Any] = {}

        async def fake_query(
            *,
            prompt: str,
            options: ClaudeAgentOptions | None = None,
            transport: Any = None,
        ) -> AsyncIterator[Message]:
            captured["prompt"] = prompt
            captured["options"] = options
            yield AssistantMessage(
                content=[TextBlock(text='{"summary": "x", "confidence": 1}')],
                model="claude-opus-4-7",
            )

        monkeypatch.setattr(claude_agent_sdk, "query", fake_query)

        client = AnthropicLlmClient(model="claude-opus-4-7")
        await client.call(
            system="SYS-MARKER",
            user="USR-MARKER",
            output_type=_ExampleOutput,
        )

        assert captured["prompt"] == "USR-MARKER"
        opts = captured["options"]
        assert isinstance(opts, ClaudeAgentOptions)
        assert opts.model == "claude-opus-4-7"
        assert opts.tools == []
        # system_prompt has the caller's text plus an appended schema instruction.
        assert isinstance(opts.system_prompt, str)
        assert "SYS-MARKER" in opts.system_prompt
        assert "JSON" in opts.system_prompt
        # The schema for _ExampleOutput should be embedded in the system prompt.
        assert "summary" in opts.system_prompt
        assert "confidence" in opts.system_prompt

    @pytest.mark.asyncio
    async def test_call_malformed_json_raises_validation_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        async def fake_query(
            *,
            prompt: str,
            options: ClaudeAgentOptions | None = None,
            transport: Any = None,
        ) -> AsyncIterator[Message]:
            yield AssistantMessage(
                content=[TextBlock(text="not json at all, just prose")],
                model="claude-opus-4-7",
            )

        monkeypatch.setattr(claude_agent_sdk, "query", fake_query)

        client = AnthropicLlmClient()
        with pytest.raises(ValidationError):
            await client.call(
                system="sys", user="usr", output_type=_ExampleOutput
            )

    @pytest.mark.asyncio
    async def test_call_schema_violation_raises_validation_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Valid JSON but wrong shape — pydantic catches it."""

        async def fake_query(
            *,
            prompt: str,
            options: ClaudeAgentOptions | None = None,
            transport: Any = None,
        ) -> AsyncIterator[Message]:
            # missing `confidence`
            yield AssistantMessage(
                content=[TextBlock(text='{"summary": "ok"}')],
                model="claude-opus-4-7",
            )

        monkeypatch.setattr(claude_agent_sdk, "query", fake_query)

        client = AnthropicLlmClient()
        with pytest.raises(ValidationError):
            await client.call(
                system="sys", user="usr", output_type=_ExampleOutput
            )

    @pytest.mark.asyncio
    async def test_call_empty_stream_raises_runtime_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No AssistantMessage / no TextBlock in the stream is a runtime failure."""

        async def fake_query(
            *,
            prompt: str,
            options: ClaudeAgentOptions | None = None,
            transport: Any = None,
        ) -> AsyncIterator[Message]:
            # Empty stream — no assistant messages at all.
            if False:  # pragma: no cover
                yield  # pyright: ignore[reportUnreachable]

        monkeypatch.setattr(claude_agent_sdk, "query", fake_query)

        client = AnthropicLlmClient()
        with pytest.raises(RuntimeError, match="no assistant text blocks"):
            await client.call(
                system="sys", user="usr", output_type=_ExampleOutput
            )

    @pytest.mark.asyncio
    async def test_invoke_skill_raises_not_implemented(self) -> None:
        client = AnthropicLlmClient()
        with pytest.raises(NotImplementedError, match="Phase 5"):
            await client.invoke_skill(name="superpowers:brainstorming", input={})
