"""Tests for TriageDecision."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from smith_acp.protocol import TriageDecision


class TestTriageDecision:
    def test_drop(self) -> None:
        d = TriageDecision(
            mode="triage", decision="drop", reason="Smith's read of the code is correct",
        )
        assert d.decision == "drop"

    def test_invalid_decision_rejected(self) -> None:
        with pytest.raises(ValidationError):
            TriageDecision.model_validate({
                "mode": "triage",
                "decision": "maybe",
                "reason": "x",
            })
