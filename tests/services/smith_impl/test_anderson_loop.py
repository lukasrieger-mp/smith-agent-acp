"""Tests for gate_with_anderson_loop."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest

from smith_acp.protocol import (
    AndersonInput,
    Finding,
    FixerReviewOutput,
    ReviewFindings,
    SpecReviewInput,
)
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _high_finding() -> Finding:
    return Finding(
        severity="high", confidence=90,
        location="x.md:1", issue="missing", suggestion="add",
    )


def _low_finding() -> Finding:
    return Finding(
        severity="low", confidence=90,
        location="x.md:1", issue="nit", suggestion="x",
    )


def _spec_input(artifact: Path) -> Callable[[int], AndersonInput]:
    def make(round_num: int) -> AndersonInput:
        return SpecReviewInput(
            mode="spec", artifact_path=artifact,
            target_repo=Path("/r"), round=round_num,
        )
    return make


def _make_session_fn(
    calls: list[tuple[list[Finding] | None, int, Path | None]],
    return_path: Path,
) -> Callable[
    [list[Finding] | None, int, Path | None], Awaitable[Path | None],
]:
    async def session_fn(
        prior_findings: list[Finding] | None,
        round_num: int,
        prior_artifact: Path | None,
    ) -> Path | None:
        calls.append((prior_findings, round_num, prior_artifact))
        return return_path
    return session_fn


class TestGateWithAndersonLoop:
    @pytest.mark.asyncio
    async def test_converges_round_1_no_findings(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        calls: list[tuple[list[Finding] | None, int, Path | None]] = []
        anderson = FakeAndersonFactory()
        result = await gate_with_anderson_loop(
            gate_name="spec",
            session_fn=_make_session_fn(calls, artifact),
            build_review_input=_spec_input(artifact),
            anderson_factory=anderson,
        )
        assert result == artifact
        assert len(calls) == 1
        assert calls[0] == (None, 1, None)

    @pytest.mark.asyncio
    async def test_converges_round_1_only_low_findings(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        calls: list[tuple[list[Finding] | None, int, Path | None]] = []
        anderson = FakeAndersonFactory()
        anderson.register_review(mode="spec", findings=ReviewFindings(
            mode="review", findings=[_low_finding()],
        ))
        result = await gate_with_anderson_loop(
            gate_name="spec",
            session_fn=_make_session_fn(calls, artifact),
            build_review_input=_spec_input(artifact),
            anderson_factory=anderson,
        )
        assert result == artifact
        assert len(calls) == 1

    @pytest.mark.asyncio
    async def test_converges_round_2_after_one_revision(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        calls: list[tuple[list[Finding] | None, int, Path | None]] = []
        anderson = FakeAndersonFactory()
        anderson.register_review_queue(mode="spec", findings_list=[
            ReviewFindings(mode="review", findings=[_high_finding()]),
            ReviewFindings(mode="review", findings=[]),
        ])
        result = await gate_with_anderson_loop(
            gate_name="spec",
            session_fn=_make_session_fn(calls, artifact),
            build_review_input=_spec_input(artifact),
            anderson_factory=anderson,
        )
        assert result == artifact
        assert len(calls) == 2
        assert calls[0] == (None, 1, None)
        assert calls[1][1] == 2
        assert calls[1][2] == artifact
        assert calls[1][0] is not None and calls[1][0][0].severity == "high"

    @pytest.mark.asyncio
    async def test_stuck_after_3_rounds_high_sev(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        calls: list[tuple[list[Finding] | None, int, Path | None]] = []
        anderson = FakeAndersonFactory()
        anderson.register_review(mode="spec", findings=ReviewFindings(
            mode="review", findings=[_high_finding()],
        ))
        with pytest.raises(GateStuckError) as exc:
            await gate_with_anderson_loop(
                gate_name="spec",
                session_fn=_make_session_fn(calls, artifact),
                build_review_input=_spec_input(artifact),
                anderson_factory=anderson,
            )
        assert exc.value.gate == "spec"
        assert exc.value.rounds == 3
        assert len(calls) == 3

    @pytest.mark.asyncio
    async def test_non_review_findings_raises_stuck(self, tmp_path: Path) -> None:
        """If Anderson returns a non-ReviewFindings shape, fail fast."""
        artifact = tmp_path / "s.md"
        calls: list[tuple[list[Finding] | None, int, Path | None]] = []

        class WrongFake:
            async def invoke(self, input: AndersonInput) -> object:
                del input
                return FixerReviewOutput(
                    mode="fixer-review", thread_validations=[],
                )

        with pytest.raises(GateStuckError) as exc:
            await gate_with_anderson_loop(
                gate_name="spec",
                session_fn=_make_session_fn(calls, artifact),
                build_review_input=_spec_input(artifact),
                anderson_factory=WrongFake(),  # type: ignore[arg-type]
            )
        assert "non-review output" in exc.value.reason
