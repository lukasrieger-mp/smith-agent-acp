"""AndersonFactory — abstraction over how callers invoke Anderson."""
from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict

from smith_acp.protocol import (
    AndersonInput,
    AndersonOutput,
    DiffReviewInput,
    FixerReviewInput,
    FixerReviewOutput,
    ReviewFindings,
    ThreadValidation,
)


class AndersonFactory(Protocol):
    """Callable surface for invoking Anderson."""

    async def invoke(self, input: AndersonInput) -> AndersonOutput: ...


class _RecordedCall(BaseModel):
    model_config = ConfigDict(frozen=True)
    mode: str
    key: str


class FakeAndersonFactory:
    """Test double supporting all 4 modes (spec/plan/diff review + fixer-review).

    - fixer-review: pre-register FixerReviewOutput per pr_number;
      default agrees with everything Smith proposed.
    - spec/plan/diff review: pre-register ReviewFindings per mode
      (or a queue of them); default is empty findings.
    """

    def __init__(self) -> None:
        self._fixer_reviews: dict[int, FixerReviewOutput] = {}
        self._review_findings: dict[str, ReviewFindings] = {}
        self._review_findings_queue: dict[str, list[ReviewFindings]] = {}
        self.calls: list[_RecordedCall] = []

    def register_fixer_review(
        self, *, pr_number: int, output: FixerReviewOutput,
    ) -> None:
        """Register Anderson's canned holistic verdict for a PR."""
        self._fixer_reviews[pr_number] = output

    def register_review(self, *, mode: str, findings: ReviewFindings) -> None:
        """Register one canned review response for the given mode."""
        self._review_findings[mode] = findings

    def register_review_queue(
        self,
        *,
        mode: str,
        findings_list: list[ReviewFindings],
    ) -> None:
        """Register a queue of responses (one per round) for the given mode."""
        self._review_findings_queue[mode] = list(findings_list)

    async def invoke(self, input: AndersonInput) -> AndersonOutput:
        if isinstance(input, FixerReviewInput):
            self.calls.append(_RecordedCall(
                mode="fixer-review", key=str(input.pr_number),
            ))
            if input.pr_number in self._fixer_reviews:
                return self._fixer_reviews[input.pr_number]
            # Default: agree with everything Smith proposed
            return FixerReviewOutput(
                mode="fixer-review",
                thread_validations=[
                    ThreadValidation(
                        thread_id=t.thread_id,
                        decision=(
                            "agree-fix" if t.action == "fix" else "agree-dismiss"
                        ),
                        reason=(
                            f"FakeAndersonFactory default: agree with Smith ({t.action})"
                        ),
                    )
                    for t in input.smith_report.thread_outcomes
                ],
                overall_concerns=[],
            )

        # Review modes (spec/plan/diff) — discriminate by mode literal
        mode = input.mode
        key = input.git_range if isinstance(input, DiffReviewInput) else str(input.artifact_path)
        self.calls.append(_RecordedCall(mode=mode, key=key))
        queue = self._review_findings_queue.get(mode)
        if queue:
            return queue.pop(0)
        if mode in self._review_findings:
            return self._review_findings[mode]
        return ReviewFindings(mode="review", findings=[])
