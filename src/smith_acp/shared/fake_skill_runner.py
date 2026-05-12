"""FakeSkillRunner — test double for skill invocations."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from smith_acp.shared.skill_invocation_record import SkillInvocationRecord


class FakeSkillRunner:
    """Test double for skill invocations.

    Each entry in `script` is `(expected_skill_name, canned_artifact_path)`.
    On .invoke_skill(), the next entry is popped; the test asserts the
    requested skill matches; the canned artifact path is returned.
    """

    def __init__(self, script: list[tuple[str, Path]]) -> None:
        self._queue: list[tuple[str, Path]] = list(script)
        self.invocations: list[SkillInvocationRecord] = []

    async def invoke_skill(self, *, name: str, input: dict[str, Any]) -> Path:
        assert self._queue, f"unexpected skill invocation (script exhausted): {name!r}"
        expected_name, artifact_path = self._queue.pop(0)
        assert expected_name == name, (
            f"unexpected skill: expected {expected_name!r}, got {name!r}"
        )
        self.invocations.append(SkillInvocationRecord(name=name, input=input))
        return artifact_path
