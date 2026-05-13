"""smith_impl_run — top-level orchestrator for one ticket.

Workflow:
  1. claim — transition the JIRA ticket + add label
  2. enrich — produce brief.md via agentic session
  3. gate_spec — agentic spec session + Anderson spec loop
  4. gate_plan — agentic plan session + Anderson plan loop
  5. gate_impl — agentic impl session + Anderson diff loop
  6. open_pr — open the GitHub PR

Each step short-circuits on failure:
  - claim failure → "error"
  - any GateStuckError → "stuck"
  - open_pr failure → "error"
"""
from __future__ import annotations

from smith_acp.protocol import ImplementTicketInput, ImplementTicketOutcome
from smith_acp.services.smith_impl.claim import claim_ticket
from smith_acp.services.smith_impl.enrich import enrich_brief
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.services.smith_impl.impl_gate import gate_impl
from smith_acp.services.smith_impl.jira_claimer import JiraClaimer
from smith_acp.services.smith_impl.open_pr import open_pr
from smith_acp.services.smith_impl.plan_gate import gate_plan
from smith_acp.services.smith_impl.pr_opener import PrOpener
from smith_acp.services.smith_impl.spec_gate import gate_spec
from smith_acp.services.smith_impl.worktree_baseliner import WorktreeBaseliner
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient


async def smith_impl_run(
    *,
    input: ImplementTicketInput,
    llm: LlmClient,
    anderson_factory: AndersonFactory,
    claimer: JiraClaimer,
    pr_opener: PrOpener,
    baseliner: WorktreeBaseliner,
) -> ImplementTicketOutcome:
    """Run one ticket end-to-end."""
    claim_result = await claim_ticket(ticket_key=input.ticket_key, claimer=claimer)
    if not claim_result.success:
        return ImplementTicketOutcome(
            result="error",
            reason=f"claim failed: {claim_result.error_message or 'unknown'}",
        )

    try:
        brief_path = await enrich_brief(
            ticket_key=input.ticket_key,
            brief_dir=input.worktree,
            target_repo=input.target_repo,
            llm=llm,
        )
        spec_path = await gate_spec(
            brief_path=brief_path,
            ticket_key=input.ticket_key,
            target_repo=input.target_repo,
            llm=llm,
            anderson_factory=anderson_factory,
        )
        plan_path = await gate_plan(
            spec_path=spec_path,
            ticket_key=input.ticket_key,
            target_repo=input.target_repo,
            llm=llm,
            anderson_factory=anderson_factory,
        )
        impl_output = await gate_impl(
            plan_path=plan_path,
            ticket_key=input.ticket_key,
            target_repo=input.target_repo,
            worktree=input.worktree,
            confident=input.confident,
            llm=llm,
            anderson_factory=anderson_factory,
            baseliner=baseliner,
        )
    except GateStuckError as e:
        return ImplementTicketOutcome(
            result="stuck",
            reason=str(e),
        )

    pr_outcome = await open_pr(
        ticket_key=input.ticket_key,
        branch=input.branch,
        worktree=input.worktree,
        spec_path=spec_path,
        plan_path=plan_path,
        opener=pr_opener,
        title=impl_output.pr_title,
        body=impl_output.pr_body,
    )
    if not pr_outcome.success:
        return ImplementTicketOutcome(
            result="error",
            reason=f"pr open failed: {pr_outcome.error_message or 'unknown'}",
        )

    return ImplementTicketOutcome(
        result="success",
        pr_url=pr_outcome.pr_url,
    )
