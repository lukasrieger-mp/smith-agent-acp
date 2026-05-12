"""Tests for SkillRunner Protocol — FakeSkillRunner already implements it."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.shared import FakeSkillRunner, SkillRunner


class TestSkillRunnerProtocol:
    def test_fake_implements_protocol(self) -> None:
        r: SkillRunner = FakeSkillRunner(script=[])
        assert r is not None

    @pytest.mark.asyncio
    async def test_fake_returns_canned_artifact(self, tmp_path: Path) -> None:
        artifact = tmp_path / "out.md"
        artifact.write_text("# hello")
        runner = FakeSkillRunner(script=[("superpowers:brainstorming", artifact)])
        result = await runner.invoke_skill(
            name="superpowers:brainstorming",
            input={"brief": "x"},
        )
        assert result == artifact
        assert result.read_text() == "# hello"
