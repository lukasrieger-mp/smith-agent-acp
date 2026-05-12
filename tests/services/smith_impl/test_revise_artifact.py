"""Tests for FakeReviseArtifact."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding
from smith_acp.services.smith_impl.revise_artifact import (
    FakeReviseArtifact,
    ReviseArtifactFn,
)


def _finding() -> Finding:
    return Finding(
        severity="high", confidence=90,
        location="x.py:1", issue="bad", suggestion="fix",
    )


class TestFakeReviseArtifact:
    @pytest.mark.asyncio
    async def test_appends_marker(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        artifact.write_text("# original\n")
        rv = FakeReviseArtifact()
        await rv.revise(artifact_path=artifact, findings=[_finding()], round_num=1)
        assert "revised round 1" in artifact.read_text()
        assert rv.revisions == [(artifact, 1)]

    def test_protocol_check(self) -> None:
        r: ReviseArtifactFn = FakeReviseArtifact()
        assert r is not None
