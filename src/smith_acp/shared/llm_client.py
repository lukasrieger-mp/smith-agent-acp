"""LlmClient Protocol — worker-facing LLM interface."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LlmClient(Protocol):
    """Worker-facing LLM interface.

    Workers depend on this Protocol, not a concrete class. Production
    implementation (AnthropicLlmClient wrapping the Claude Agent SDK)
    lands in Phase 2; tests inject FakeLlmClient / FakeSkillRunner.

    Two methods cover everything workers need:
      - .call() for typed structured-output LLM calls
      - .invoke_skill() for delegating to a superpowers skill via the
        Agent SDK plugin loader
    """

    async def call(
        self,
        *,
        system: str,
        user: str,
        output_type: type[T],
    ) -> T: ...

    async def invoke_skill(
        self,
        *,
        name: str,
        input: dict[str, Any],
    ) -> Path: ...
