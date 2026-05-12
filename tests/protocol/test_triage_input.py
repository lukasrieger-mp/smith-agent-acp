"""Tests for TriageInput."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.protocol import TriageInput


class TestTriageInput:
    def test_basic(self) -> None:
        msg = TriageInput(
            mode="triage",
            thread_id="PRRT_abc123",
            finding_summary="Reviewer says null check is missing",
            proposed_action="dismiss-not-applicable",
            smith_reasoning="The cast happens after an explicit isNullOrEmpty check.",
            target_repo=Path("/repos/x"),
            worktree=Path("/repos/x/.smith/worktrees/y"),
        )
        assert msg.proposed_action == "dismiss-not-applicable"

    def test_invalid_action_rejected(self) -> None:
        with pytest.raises(ValidationError):
            TriageInput.model_validate({
                "mode": "triage",
                "thread_id": "PRRT_x",
                "finding_summary": "x",
                "proposed_action": "ignore",
                "smith_reasoning": "x",
                "target_repo": "/repos/x",
                "worktree": "/repos/x/wt",
            })
