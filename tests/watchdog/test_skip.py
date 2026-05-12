"""Tests for Skip decision."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from smith_acp.watchdog import Skip


class TestSkip:
    def test_basic(self) -> None:
        s = Skip(reason="impl cap 2/2")
        assert s.reason == "impl cap 2/2"

    def test_empty_reason_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Skip(reason="")
