"""Stub smith-impl worker — returns a canned success outcome."""
from __future__ import annotations

from smith_acp.protocol import ImplementTicketInput, ImplementTicketOutcome


def smith_impl_stub(_input: ImplementTicketInput) -> ImplementTicketOutcome:
    """Return a canned success outcome — Phase 2 stub."""
    return ImplementTicketOutcome(
        result="success",
        pr_url="https://github.com/stub/repo/pull/1",
        log_entries=[],
    )
