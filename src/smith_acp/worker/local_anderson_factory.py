"""LocalAndersonFactory — in-process production AndersonFactory.

Wraps anderson_run(input, llm) directly. Used inside smith-impl and
smith-fixer worker processes to invoke Anderson without spawning a
separate subprocess.
"""
from __future__ import annotations

from smith_acp.protocol import AndersonInput, AndersonOutput
from smith_acp.services.anderson.run import anderson_run
from smith_acp.shared.llm_client import LlmClient


class LocalAndersonFactory:
    """Production AndersonFactory — invokes anderson_run in-process."""

    def __init__(self, *, llm: LlmClient) -> None:
        self._llm = llm

    async def invoke(self, input: AndersonInput) -> AndersonOutput:
        return await anderson_run(input, self._llm)
