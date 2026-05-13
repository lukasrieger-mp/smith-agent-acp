"""LlmClient Protocol — worker-facing LLM interface."""
from __future__ import annotations

from pathlib import Path
from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LlmClient(Protocol):
    """Worker-facing LLM interface.

    Two methods:
      - .call() — typed single-turn structured-output (no tools)
      - .run_agentic_session() — typed final-JSON with full tool/plugin
        access for the agent during the session
    """

    async def call(
        self,
        *,
        system: str,
        user: str,
        output_type: type[T],
    ) -> T: ...

    async def run_agentic_session(
        self,
        *,
        system: str,
        user: str,
        cwd: Path,
        output_type: type[T],
    ) -> T: ...
