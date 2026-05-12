"""ActiveSmiths — the full active-smiths roster."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from smith_acp.state.active_smith_pair import ActiveSmithPair


class ActiveSmiths(BaseModel):
    """The full active-smiths roster — cap accounting state."""
    model_config = ConfigDict(extra="forbid")

    pairs: list[ActiveSmithPair] = Field(default_factory=lambda: [])

    def count(self, role: Literal["impl", "fixer"] | None = None) -> int:
        if role is None:
            return len(self.pairs)
        return sum(1 for p in self.pairs if p.role == role)

    def has_subject(self, subject: str) -> bool:
        return any(p.subject == subject for p in self.pairs)

    def add(self, pair: ActiveSmithPair) -> None:
        if any(p.smith_name == pair.smith_name for p in self.pairs):
            raise ValueError(f"smith {pair.smith_name!r} already active")
        self.pairs.append(pair)

    def remove_by_name(self, smith_name: str) -> None:
        """No-op if the name isn't present — idempotent on cleanup paths."""
        self.pairs = [p for p in self.pairs if p.smith_name != smith_name]
