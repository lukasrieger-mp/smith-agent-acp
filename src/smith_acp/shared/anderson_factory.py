"""AndersonFactory — abstraction over how callers invoke Anderson.

Production: wraps the daemon's worker-spawn mechanism. Tests inject
FakeAndersonFactory, pre-registering responses per mode/thread_id.
"""
from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict

from smith_acp.protocol import (
    AndersonInput,
    AndersonOutput,
    DiffReviewInput,
    ReviewFindings,
    TriageDecision,
    TriageInput,
)


class AndersonFactory(Protocol):
    """Callable surface for invoking Anderson."""

    async def invoke(self, input: AndersonInput) -> AndersonOutput: ...


class _RecordedCall(BaseModel):
    model_config = ConfigDict(frozen=True)
    mode: str
    key: str


class FakeAndersonFactory:
    """Test double supporting all 4 modes.

    - Triage: register decisions per thread_id; default is "hold".
    - Review (spec/plan/diff): register ReviewFindings per mode; default is empty findings.
      For per-round responses, use register_review_queue.
    """

    def __init__(self) -> None:
        self._triage_decisions: dict[str, TriageDecision] = {}
        self._review_findings: dict[str, ReviewFindings] = {}
        self._review_findings_queue: dict[str, list[ReviewFindings]] = {}
        self.calls: list[_RecordedCall] = []

    def register_decision(self, *, thread_id: str, decision: TriageDecision) -> None:
        self._triage_decisions[thread_id] = decision

    def register_review(self, *, mode: str, findings: ReviewFindings) -> None:
        """Register one canned review response for the given mode."""
        self._review_findings[mode] = findings

    def register_review_queue(
        self,
        *,
        mode: str,
        findings_list: list[ReviewFindings],
    ) -> None:
        """Register a queue of responses (one per round) for the given mode.

        Each call pops the next; once exhausted, falls back to register_review
        or default empty findings.
        """
        self._review_findings_queue[mode] = list(findings_list)

    async def invoke(self, input: AndersonInput) -> AndersonOutput:
        if isinstance(input, TriageInput):
            self.calls.append(_RecordedCall(mode="triage", key=input.thread_id))
            if input.thread_id in self._triage_decisions:
                return self._triage_decisions[input.thread_id]
            return TriageDecision(
                mode="triage",
                decision="hold",
                reason="FakeAndersonFactory: no decision registered; defaulting to hold",
            )
        # Review-mode (spec/plan/diff) — discriminate by mode literal
        assert not isinstance(input, TriageInput)
        mode = input.mode
        key = (
            str(input.git_range)
            if isinstance(input, DiffReviewInput)
            else str(input.artifact_path)
        )
        self.calls.append(_RecordedCall(mode=mode, key=key))
        queue = self._review_findings_queue.get(mode)
        if queue:
            return queue.pop(0)
        if mode in self._review_findings:
            return self._review_findings[mode]
        return ReviewFindings(mode="review", findings=[])
