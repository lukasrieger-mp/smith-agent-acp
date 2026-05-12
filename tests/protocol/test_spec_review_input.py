"""Tests for SpecReviewInput."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.protocol import SpecReviewInput


class TestSpecReviewInput:
    def test_round_must_be_positive(self) -> None:
        msg = SpecReviewInput(
            mode="spec",
            artifact_path=Path("/repos/x/docs/spec.md"),
            target_repo=Path("/repos/x"),
            round=1,
        )
        assert msg.round == 1
        with pytest.raises(ValidationError):
            SpecReviewInput(
                mode="spec",
                artifact_path=Path("/repos/x/docs/spec.md"),
                target_repo=Path("/repos/x"),
                round=0,
            )
