"""Tests for Finding."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from smith_acp.protocol import Finding


class TestFinding:
    def test_valid_high_confidence(self) -> None:
        f = Finding(
            severity="high",
            confidence=85,
            location="src/foo.kt:42",
            issue="NPE when upstream returns empty Optional",
            suggestion="Use Optional.orElseThrow with explicit message",
        )
        assert f.confidence == 85

    def test_confidence_must_be_80_or_above(self) -> None:
        with pytest.raises(ValidationError):
            Finding(
                severity="low",
                confidence=70,
                location="x:1",
                issue="x",
                suggestion="x",
            )
