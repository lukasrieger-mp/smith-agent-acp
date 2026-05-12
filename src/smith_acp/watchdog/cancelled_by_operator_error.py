"""CancelledByOperatorError — raised when the registry has a pending request."""
from __future__ import annotations


class CancelledByOperatorError(Exception):
    """Operator requested cancellation; dispatcher refuses to start a new run."""

    def __init__(self, *, subject: str) -> None:
        super().__init__(f"subject {subject!r} has pending cancellation request")
        self.subject = subject
