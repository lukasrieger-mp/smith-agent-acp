"""FakeLlmClient — test double for LlmClient invocations."""
from __future__ import annotations

from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from smith_acp.shared.llm_call_record import LlmCallRecord

T = TypeVar("T", bound=BaseModel)


class FakeLlmClient:
    """Test double — returns canned responses from scripted lists.

    Each entry in `call_script` is `(prompt_fragment, response)`. On each
    .call(), the next entry is popped; the test asserts that the prompt's
    `user` arg contains the fragment, and the canned response is returned.

    Each entry in `agentic_session_script` is `(prompt_fragment, response)`.
    On each .run_agentic_session(), the next entry is popped from
    `_session_queue`; the user prompt must contain the fragment and the
    response must match output_type.

    Call history is recorded in `.calls` and `.session_calls` respectively.
    """

    def __init__(
        self,
        call_script: list[tuple[str, BaseModel]] | None = None,
        agentic_session_script: list[tuple[str, BaseModel]] | None = None,
    ) -> None:
        self._call_queue: list[tuple[str, BaseModel]] = list(call_script or [])
        self._session_queue: list[tuple[str, BaseModel]] = list(agentic_session_script or [])
        self.calls: list[LlmCallRecord] = []
        self.session_calls: list[LlmCallRecord] = []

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

    async def run_agentic_session(
        self,
        *,
        system: str,
        user: str,
        cwd: Path,
        output_type: type[T],
    ) -> T:
        assert self._session_queue, (
            f"unexpected agentic session (script exhausted): user={user[:200]!r}"
        )
        expected_fragment, response = self._session_queue.pop(0)
        assert expected_fragment in user, (
            f"session prompt mismatch: expected fragment {expected_fragment!r} not found "
            f"in user={user[:300]!r}"
        )
        assert isinstance(response, output_type), (
            f"session output type mismatch: scripted response is {type(response).__name__}, "
            f"caller asked for {output_type.__name__}"
        )
        self.session_calls.append(LlmCallRecord(
            system=system,
            user=user,
            output_type_name=output_type.__name__,
        ))
        return response
