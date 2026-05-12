"""AndersonFactory — abstraction over how smith-fixer invokes Anderson for triage.

Production: wraps the daemon's worker-spawn mechanism. Tests inject
FakeAndersonFactory with pre-registered decisions per thread_id.
"""
from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict

from smith_acp.protocol import TriageDecision, TriageInput


class AndersonFactory(Protocol):
    """Callable surface smith-fixer depends on for triage validation."""

    async def invoke(self, input: TriageInput) -> TriageDecision: ...


class _RecordedCall(BaseModel):
    model_config = ConfigDict(frozen=True)
    thread_id: str
    proposed_action: str


class FakeAndersonFactory:
    """Test double. Pre-register decisions per thread_id; defaults to hold."""

    def __init__(self) -> None:
        self._decisions: dict[str, TriageDecision] = {}
        self.calls: list[_RecordedCall] = []

    def register_decision(self, *, thread_id: str, decision: TriageDecision) -> None:
        self._decisions[thread_id] = decision

    async def invoke(self, input: TriageInput) -> TriageDecision:
        self.calls.append(_RecordedCall(
            thread_id=input.thread_id,
            proposed_action=input.proposed_action,
        ))
        if input.thread_id in self._decisions:
            return self._decisions[input.thread_id]
        return TriageDecision(
            mode="triage",
            decision="hold",
            reason="FakeAndersonFactory: no decision registered; defaulting to hold",
        )
