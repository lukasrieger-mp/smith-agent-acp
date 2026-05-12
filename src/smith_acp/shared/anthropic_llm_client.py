"""AnthropicLlmClient — production LlmClient wrapping claude-agent-sdk."""
from __future__ import annotations

from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class AnthropicLlmClient:
    """Production LlmClient backed by claude-agent-sdk.

    Constructed once per worker process with the desired model. Each
    .call() / .invoke_skill() routes through the Agent SDK.

    Important: this class is NOT exercised against the real Anthropic
    API in unit tests. Workers that use it inject FakeLlmClient in
    their own tests. Real API calls happen only at runtime.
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

        Phase 2 ships this method as a stub raising NotImplementedError —
        wiring to claude-agent-sdk lands in Phase 3 when anderson first
        needs it. The Protocol signature is locked in so callers can
        depend on it.
        """
        raise NotImplementedError(
            "AnthropicLlmClient.call wiring to claude-agent-sdk lands in Phase 3"
        )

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
