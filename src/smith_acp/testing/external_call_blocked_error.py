"""ExternalCallBlockedError — raised when a network-going subprocess is blocked in tests."""
from __future__ import annotations

from collections.abc import Sequence


class ExternalCallBlockedError(Exception):
    """Test guard intercepted an external-service subprocess invocation."""

    def __init__(self, *, argv: Sequence[str]) -> None:
        super().__init__(
            f"external-service subprocess blocked in tests: argv={list(argv)!r}. "
            "Use the `fp` fixture (pytest-subprocess) to mock this call."
        )
        self.argv = tuple(argv)
