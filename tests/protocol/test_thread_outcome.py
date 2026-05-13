"""Tests for ThreadOutcome."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from smith_acp.protocol import ThreadOutcome


class TestThreadOutcome:
    def test_basic_construction(self) -> None:
        outcome = ThreadOutcome(
            thread_id="PRRT_abc123",
            action="fix",
            reasoning="The null check is genuinely missing.",
        )
        assert outcome.thread_id == "PRRT_abc123"
        assert outcome.action == "fix"

    def test_extra_field_rejected(self) -> None:
        with pytest.raises(ValidationError):
            ThreadOutcome.model_validate({
                "thread_id": "PRRT_x",
                "action": "fix",
                "reasoning": "x",
                "unexpected": "field",
            })

    def test_empty_thread_id_rejected(self) -> None:
        with pytest.raises(ValidationError):
            ThreadOutcome(
                thread_id="",
                action="fix",
                reasoning="x",
            )

    def test_all_action_values(self) -> None:
        for action in ("fix", "dismiss-not-applicable", "dismiss-not-worth-it"):
            outcome = ThreadOutcome(thread_id="PRRT_x", action=action, reasoning="r")  # type: ignore[arg-type]
            assert outcome.action == action
