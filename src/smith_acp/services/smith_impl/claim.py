"""claim_ticket — pipeline step that delegates to the injected JiraClaimer."""
from __future__ import annotations

from smith_acp.services.smith_impl.jira_claimer import ClaimOutcome, JiraClaimer


async def claim_ticket(*, ticket_key: str, claimer: JiraClaimer) -> ClaimOutcome:
    """Claim a ticket via the injected JiraClaimer.

    Thin wrapper kept as a function so the pipeline reads top-to-bottom.
    """
    return await claimer.claim(ticket_key=ticket_key)
