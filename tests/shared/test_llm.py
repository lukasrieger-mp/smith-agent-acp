"""Tests for the LlmClient Protocol and FakeLlmClient."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from smith_acp.shared import FakeLlmClient, LlmCallRecord


class ExampleOutput(BaseModel):
    summary: str
    confidence: int


class OtherOutput(BaseModel):
    value: str


class TestFakeLlmClient:
    @pytest.mark.asyncio
    async def test_returns_canned_response(self) -> None:
        canned = ExampleOutput(summary="x", confidence=90)
        client = FakeLlmClient(call_script=[("review this spec", canned)])
        result = await client.call(
            system="you are anderson",
            user="review this spec at docs/spec.md",
            output_type=ExampleOutput,
        )
        assert result == canned

    @pytest.mark.asyncio
    async def test_prompt_fragment_must_match(self) -> None:
        client = FakeLlmClient(
            call_script=[("expected fragment", ExampleOutput(summary="x", confidence=90))],
        )
        with pytest.raises(AssertionError, match="prompt mismatch"):
            await client.call(
                system="x",
                user="completely different prompt",
                output_type=ExampleOutput,
            )

    @pytest.mark.asyncio
    async def test_output_type_must_match(self) -> None:
        class WrongOutput(BaseModel):
            other: str

        client = FakeLlmClient(
            call_script=[("review", ExampleOutput(summary="x", confidence=90))],
        )
        with pytest.raises(AssertionError, match="output type mismatch"):
            await client.call(system="x", user="review", output_type=WrongOutput)

    @pytest.mark.asyncio
    async def test_unscripted_call_raises(self) -> None:
        client = FakeLlmClient(call_script=[])
        with pytest.raises(AssertionError, match="unexpected call"):
            await client.call(system="x", user="anything", output_type=ExampleOutput)

    @pytest.mark.asyncio
    async def test_records_calls(self) -> None:
        client = FakeLlmClient(call_script=[
            ("first", ExampleOutput(summary="a", confidence=90)),
            ("second", ExampleOutput(summary="b", confidence=85)),
        ])
        await client.call(system="s1", user="first call", output_type=ExampleOutput)
        await client.call(system="s2", user="second call", output_type=ExampleOutput)
        assert len(client.calls) == 2
        assert isinstance(client.calls[0], LlmCallRecord)
        assert client.calls[0].user == "first call"
        assert client.calls[1].user == "second call"


class TestFakeLlmClientRunAgenticSession:
    @pytest.mark.asyncio
    async def test_returns_canned_response(self, tmp_path: Path) -> None:
        canned = ExampleOutput(summary="done", confidence=99)
        client = FakeLlmClient(agentic_session_script=[("review this spec", canned)])
        result = await client.run_agentic_session(
            system="you are anderson",
            user="review this spec at docs/spec.md",
            cwd=tmp_path,
            output_type=ExampleOutput,
        )
        assert result == canned

    @pytest.mark.asyncio
    async def test_prompt_fragment_must_match(self, tmp_path: Path) -> None:
        client = FakeLlmClient(
            agentic_session_script=[
                ("expected fragment", ExampleOutput(summary="x", confidence=90))
            ],
        )
        with pytest.raises(AssertionError, match="session prompt mismatch"):
            await client.run_agentic_session(
                system="x",
                user="completely different prompt",
                cwd=tmp_path,
                output_type=ExampleOutput,
            )

    @pytest.mark.asyncio
    async def test_output_type_must_match(self, tmp_path: Path) -> None:
        client = FakeLlmClient(
            agentic_session_script=[
                ("review", ExampleOutput(summary="x", confidence=90))
            ],
        )
        with pytest.raises(AssertionError, match="session output type mismatch"):
            await client.run_agentic_session(
                system="x",
                user="review",
                cwd=tmp_path,
                output_type=OtherOutput,
            )

    @pytest.mark.asyncio
    async def test_unscripted_session_raises(self, tmp_path: Path) -> None:
        client = FakeLlmClient(agentic_session_script=[])
        with pytest.raises(AssertionError, match="unexpected agentic session"):
            await client.run_agentic_session(
                system="x",
                user="anything",
                cwd=tmp_path,
                output_type=ExampleOutput,
            )

    @pytest.mark.asyncio
    async def test_records_sessions(self, tmp_path: Path) -> None:
        client = FakeLlmClient(
            agentic_session_script=[
                ("first task", ExampleOutput(summary="a", confidence=90)),
                ("second task", ExampleOutput(summary="b", confidence=85)),
            ]
        )
        await client.run_agentic_session(
            system="s1", user="first task details", cwd=tmp_path, output_type=ExampleOutput
        )
        await client.run_agentic_session(
            system="s2", user="second task details", cwd=tmp_path, output_type=ExampleOutput
        )
        assert len(client.session_calls) == 2
        assert isinstance(client.session_calls[0], LlmCallRecord)
        assert client.session_calls[0].user == "first task details"
        assert client.session_calls[1].user == "second task details"

    @pytest.mark.asyncio
    async def test_call_and_session_are_independent_scripts(
        self, tmp_path: Path
    ) -> None:
        call_response = ExampleOutput(summary="call result", confidence=80)
        session_response = ExampleOutput(summary="session result", confidence=95)
        client = FakeLlmClient(
            call_script=[("call fragment", call_response)],
            agentic_session_script=[("session fragment", session_response)],
        )
        call_result = await client.call(
            system="sys", user="call fragment here", output_type=ExampleOutput
        )
        session_result = await client.run_agentic_session(
            system="sys", user="session fragment here", cwd=tmp_path, output_type=ExampleOutput
        )
        assert call_result == call_response
        assert session_result == session_response
        assert len(client.calls) == 1
        assert len(client.session_calls) == 1


