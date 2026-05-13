"""Root-level test guardrails.

Two belts prevent tests from accidentally calling real external services:

  1. Network sockets: AF_INET/AF_INET6 disabled at the socket layer via
     pytest-socket (configured in pyproject.toml via
     ``--disable-socket --allow-unix-socket``).  AF_UNIX remains allowed
     (it's local-only and required for daemon-socket tests).

  2. Subprocess argv: any subprocess invocation whose argv matches a
     known network-going command (gh, curl, wget, ssh, git push, ...)
     is blocked by an autouse monkeypatch wrapper.

Tests that exercise a wrapper around an external service use the
pytest-subprocess `fp` fixture for per-test mocking. fp's patches
shadow the autouse wrapper via standard monkeypatch LIFO teardown.
"""
from __future__ import annotations

import pytest

from smith_acp.testing.subprocess_guard import install_guards


@pytest.fixture(autouse=True)
def _block_external_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:  # pyright: ignore[reportUnusedFunction]
    """Autouse: block subprocess calls whose argv is a network-going command."""
    install_guards(monkeypatch)
