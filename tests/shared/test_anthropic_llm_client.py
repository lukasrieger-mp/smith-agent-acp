"""Tests for AnthropicLlmClient.

These verify the class CONSTRUCTS correctly and exposes the LlmClient
Protocol surface. They do NOT call the real Anthropic API. Per-worker
integration tests in Phase 3+ stub the underlying SDK.
"""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from smith_acp.shared import AnthropicLlmClient, LlmClient


class _ExampleOutput(BaseModel):
    x: int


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
    async def test_call_raises_not_implemented(self) -> None:
        client = AnthropicLlmClient()
        with pytest.raises(NotImplementedError, match="Phase 3"):
            await client.call(system="x", user="y", output_type=_ExampleOutput)

    @pytest.mark.asyncio
    async def test_invoke_skill_raises_not_implemented(self) -> None:
        client = AnthropicLlmClient()
        with pytest.raises(NotImplementedError, match="Phase 5"):
            await client.invoke_skill(name="superpowers:brainstorming", input={})
