"""FakeLlmClient — test double for LlmClient.call() invocations."""
from __future__ import annotations

from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from smith_acp.shared.llm_call_record import LlmCallRecord

T = TypeVar("T", bound=BaseModel)


class FakeLlmClient:
    """Test double — returns canned responses from a scripted list.

    Each entry in `call_script` is `(prompt_fragment, response)`. On each
    .call(), the next entry is popped; the test asserts that the prompt's
    `user` arg contains the fragment, and the canned response is returned.

    .invoke_skill() raises — use FakeSkillRunner for that.
    """

    def __init__(self, call_script: list[tuple[str, BaseModel]]) -> None:
        self._call_queue: list[tuple[str, BaseModel]] = list(call_script)
        self.calls: list[LlmCallRecord] = []

    async def call(
        self,
        *,
        system: str,
        user: str,
        output_type: type[T],
    ) -> T:
        assert self._call_queue, (
            f"unexpected call (script exhausted): user={user[:200]!r}"
        )
        expected_fragment, response = self._call_queue.pop(0)
        assert expected_fragment in user, (
            f"prompt mismatch: expected fragment {expected_fragment!r} not found "
            f"in user={user[:300]!r}"
        )
        assert isinstance(response, output_type), (
            f"output type mismatch: scripted response is {type(response).__name__}, "
            f"caller asked for {output_type.__name__}"
        )
        self.calls.append(LlmCallRecord(
            system=system,
            user=user,
            output_type_name=output_type.__name__,
        ))
        return response

    async def invoke_skill(self, *, name: str, input: dict[str, Any]) -> Path:
        raise AssertionError(
            "FakeLlmClient does not implement invoke_skill; use FakeSkillRunner separately"
        )
