"""SkillRunner — invokes a superpowers skill, returns the artifact path.

Production: wraps claude-agent-sdk's plugin loader to delegate writing/doing
work to a packaged superpowers skill, then returns the path the skill wrote.
Tests use FakeSkillRunner with pre-scripted (skill_name, artifact_path) pairs.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol


class SkillRunner(Protocol):
    """Invoke a named superpowers skill and return the artifact path it produced."""

    async def invoke_skill(self, *, name: str, input: dict[str, Any]) -> Path: ...
