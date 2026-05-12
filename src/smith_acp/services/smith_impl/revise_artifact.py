"""ReviseArtifactFn — abstraction over the LLM call that rewrites an artifact.

Given the current artifact + Anderson's findings, produces an updated artifact
in-place (overwrites the file). Production (Phase 5.x) wires this to an LLM
call; Phase 5 uses FakeReviseArtifact that simply appends a marker line per
round (so the test can see revisions happened).
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from smith_acp.protocol import Finding


class ReviseArtifactFn(Protocol):
    async def revise(
        self,
        *,
        artifact_path: Path,
        findings: list[Finding],
        round_num: int,
    ) -> None: ...


class FakeReviseArtifact:
    """Test double — appends a marker line per revision so tests can verify.

    Real production version reads the artifact, prompts the LLM with the
    findings, writes the LLM's output back. This fake just stamps a marker.
    """

    def __init__(self) -> None:
        self.revisions: list[tuple[Path, int]] = []

    async def revise(
        self,
        *,
        artifact_path: Path,
        findings: list[Finding],
        round_num: int,
    ) -> None:
        del findings
        self.revisions.append((artifact_path, round_num))
        with artifact_path.open("a") as f:
            f.write(f"\n<!-- revised round {round_num} -->\n")
