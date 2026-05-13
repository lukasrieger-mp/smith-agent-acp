"""JiraClaimer — abstraction over JIRA claim (transition + add label).

Production: AcliJiraClaimer shells out to `acli jira workitem`.
Tests inject FakeJiraClaimer.
"""
from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict

from smith_acp.shared.acli import _read_labels, _run_acli  # pyright: ignore[reportPrivateUsage]


class ClaimOutcome(BaseModel):
    """Result of attempting to claim a JIRA ticket."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    success: bool
    error_message: str | None = None


class JiraClaimer(Protocol):
    async def claim(self, *, ticket_key: str) -> ClaimOutcome: ...


class FakeJiraClaimer:
    """Test double. Defaults to success; can be configured to fail next call."""

    def __init__(self) -> None:
        self._next_failure: str | None = None
        self.calls: list[str] = []

    def fail_next(self, error_message: str) -> None:
        self._next_failure = error_message

    async def claim(self, *, ticket_key: str) -> ClaimOutcome:
        self.calls.append(ticket_key)
        if self._next_failure is not None:
            msg = self._next_failure
            self._next_failure = None
            return ClaimOutcome(success=False, error_message=msg)
        return ClaimOutcome(success=True)


class AcliJiraClaimer:
    """Production JiraClaimer — shells out to `acli jira workitem`.

    Three steps per claim:
      1. Read current labels via `acli jira workitem view`
      2. Transition to target_status via `acli jira workitem transition`
      3. Append smith_label via `acli jira workitem edit --labels CSV`
         using a read-modify-write pattern (acli's --labels REPLACES the
         label list; there is no native --add-label). Step 3 is idempotent:
         skipped when the label is already in step 1's read.
    """

    def __init__(
        self,
        *,
        target_status: str,
        smith_label: str = "smith-implementing",
    ) -> None:
        self._target_status = target_status
        self._smith_label = smith_label

    async def claim(self, *, ticket_key: str) -> ClaimOutcome:
        try:
            current_labels = await _read_labels(ticket_key)
        except RuntimeError as e:
            return ClaimOutcome(
                success=False,
                error_message=f"label read failed: {e}",
            )

        rc, _, stderr = await _run_acli(
            "jira", "workitem", "transition",
            "--key", ticket_key,
            "--status", self._target_status,
            "--yes",
        )
        if rc != 0:
            return ClaimOutcome(
                success=False,
                error_message=f"transition failed: {stderr.strip()[:500]}",
            )

        if self._smith_label in current_labels:
            return ClaimOutcome(success=True)

        merged = ",".join([*current_labels, self._smith_label])
        rc, _, stderr = await _run_acli(
            "jira", "workitem", "edit",
            "--key", ticket_key,
            "--labels", merged,
            "--yes",
        )
        if rc != 0:
            return ClaimOutcome(
                success=False,
                error_message=f"label edit failed: {stderr.strip()[:500]}",
            )
        return ClaimOutcome(success=True)
