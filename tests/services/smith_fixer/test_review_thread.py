"""Tests for ReviewThread."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from smith_acp.services.smith_fixer.review_thread import ReviewThread


class TestReviewThread:
    def test_basic(self) -> None:
        t = ReviewThread(
            thread_id="PRRT_abc",
            path="src/foo.kt",
            line=42,
            body="Null check missing here",
            author="alice",
        )
        assert t.thread_id == "PRRT_abc"
        assert t.line == 42

    def test_optional_line(self) -> None:
        # Some review threads aren't tied to a specific line (e.g. file-level)
        t = ReviewThread(
            thread_id="PRRT_x",
            path="src/foo.kt",
            line=None,
            body="x",
            author="alice",
        )
        assert t.line is None

    def test_thread_id_required(self) -> None:
        with pytest.raises(ValidationError):
            ReviewThread(   # type: ignore[call-arg]
                path="src/foo.kt",
                line=1,
                body="x",
                author="a",
            )

    def test_extra_field_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            ReviewThread.model_validate({
                "thread_id": "x", "path": "x", "line": 1, "body": "x", "author": "a",
                "extra": "no",
            })
