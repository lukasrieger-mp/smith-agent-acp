"""GateStuckError — raised when a gate exhausts its rounds with high-sev findings."""
from __future__ import annotations


class GateStuckError(Exception):
    """A pipeline gate exhausted its rounds without converging."""

    def __init__(self, *, gate: str, rounds: int, reason: str) -> None:
        super().__init__(f"gate {gate!r} stuck after {rounds} round(s): {reason}")
        self.gate = gate
        self.rounds = rounds
        self.reason = reason
