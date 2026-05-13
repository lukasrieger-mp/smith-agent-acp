"""Tests for ThreadValidation."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from smith_acp.protocol import ThreadValidation


class TestThreadValidation:
    def test_agree_fix(self) -> None:
        v = ThreadValidation(thread_id="PRRT_1", decision="agree-fix", reason="Correct fix.")
        assert v.decision == "agree-fix"

    def test_all_decision_values(self) -> None:
        for decision in ("agree-fix", "agree-dismiss", "disagree-must-fix", "escalate"):
            v = ThreadValidation(thread_id="PRRT_x", decision=decision, reason="r")  # type: ignore[arg-type]
            assert v.decision == decision

    def test_extra_field_rejected(self) -> None:
        with pytest.raises(ValidationError):
            ThreadValidation.model_validate({
                "thread_id": "PRRT_x",
                "decision": "agree-fix",
                "reason": "x",
                "unexpected": "field",
            })

    def test_empty_reason_rejected(self) -> None:
        with pytest.raises(ValidationError):
            ThreadValidation(thread_id="PRRT_x", decision="agree-fix", reason="")
