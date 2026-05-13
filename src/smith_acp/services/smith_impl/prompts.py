"""System prompts + user-prompt helpers for smith-impl's three gate sessions.

Each gate (spec / plan / impl) has:
  - a constant system prompt (full tool/skill access; STRONGLY RECOMMENDED
    skills named per gate)
  - a user-prompt builder that folds in `prior_findings` on round >= 2

`render_prior_findings` is shared — Anderson's high-severity findings render
as a markdown bullet list with location, issue, and suggestion.
"""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import Finding


def render_prior_findings(
    findings: list[Finding] | None, round_num: int,
) -> str:
    """Render Anderson's prior-round findings as a markdown user-prompt section.

    Returns the empty string when there are no high-severity findings to act on
    (round 1, or findings list contains only medium/low severity).
    """
    if not findings:
        return ""
    high_sev = [f for f in findings if f.severity == "high"]
    if not high_sev:
        return ""
    lines = [
        "",
        f"## Anderson's findings from round {round_num - 1}",
        "",
        "Revise the artifact in place to address each finding below.",
        "",
    ]
    for f in high_sev:
        lines.append(f"- **{f.location}**: {f.issue}")
        lines.append(f"    suggestion: {f.suggestion}")
    return "\n".join(lines)


SPEC_SYSTEM_PROMPT = """\
You are Smith, producing the implementation spec for a ticket.

Read the brief at the provided path. Read the repository's CLAUDE.md
hierarchy and relevant code. Write the spec as a markdown file under
`docs/superpowers/specs/`. Filename convention:
`<date>-<ticket_key>-<topic>-design.md`. You pick `<date>` (YYYY-MM-DD)
and `<topic>` (kebab-case slug from the ticket).

On round >= 2, the user prompt will name `prior_artifact_path` — read
that file and revise it in place; do NOT create a new file.

You have FULL Claude Code tool access and every installed plugin/skill.
STRONGLY RECOMMENDED: use `superpowers:brainstorming` for the spec
exploration. You may use any other tool or skill that helps.

When done, emit a single JSON `_SpecSessionOutput` whose `artifact_path`
field is the absolute path to the spec you wrote. The JSON is the
LAST thing you write — no prose or commentary after it.
"""


PLAN_SYSTEM_PROMPT = """\
You are Smith, producing the implementation plan from an approved spec.

Read the spec at the provided path. Write the plan as a markdown file
under `docs/superpowers/plans/`. Filename convention:
`<date>-<ticket_key>-<topic>.md`. You pick `<date>` and `<topic>`.

On round >= 2, the user prompt will name `prior_artifact_path` — read
that file and revise it in place; do NOT create a new file.

You have FULL Claude Code tool access and every installed plugin/skill.
STRONGLY RECOMMENDED: use `superpowers:writing-plans` for the planning
work. You may use any other tool or skill that helps.

When done, emit a single JSON `_PlanSessionOutput` whose `artifact_path`
field is the absolute path to the plan you wrote. The JSON is the
LAST thing you write — no prose or commentary after it.
"""


IMPL_SYSTEM_PROMPT_DEFAULT = """\
You are Smith, implementing an approved plan inside a clean worktree.

Read the plan at the provided path. Implement it. The worktree IS the
artifact — your edits land directly in the files.

You have FULL Claude Code tool access and every installed plugin/skill.
STRONGLY RECOMMENDED: use `superpowers:subagent-driven-development` to
execute the plan task-by-task with discipline. You may use any other
tool or skill that helps.

Quality gate: after your edits, run `./quality-check.sh` via Bash from
the worktree root. If it fails, fix the breakage and re-run. Iterate
until it passes. Only emit the final JSON once `./quality-check.sh`
exits 0. If the script is missing, skip this step.

On round >= 2, the user prompt will list Anderson's findings from the
prior round. Inspect the current worktree state (git diff against the
baseline), address each finding, re-run the quality gate, and emit a
fresh `ImplSessionOutput`.

PR content (required fields in your output):
  - pr_title: `[<TICKET-KEY>] <one-line summary>` (e.g.
    "[APP-1234] Add dark mode toggle")
  - pr_body: markdown with at least these sections:
      * **JIRA**: reference to the ticket key
      * **What changed**: bullet list of high-level changes
      * **How it was tested**: enumerate the commands you ran
        (e.g. ./quality-check.sh output, specific test invocations)
      * footer noting Smith generated this draft

When done, emit a single JSON `ImplSessionOutput` with `summary`,
`files_edited`, `pr_title`, and `pr_body`. The JSON is the LAST thing
you write.
"""


IMPL_SYSTEM_PROMPT_CONFIDENT = """\
You are Smith, implementing an approved plan inside a clean worktree.

Read the plan at the provided path. Implement it. The worktree IS the
artifact — your edits land directly in the files.

You have FULL Claude Code tool access and every installed plugin/skill.
STRONGLY RECOMMENDED: use `superpowers:subagent-driven-development` to
execute the plan task-by-task with discipline. You may use any other
tool or skill that helps.

The user has marked this ticket as CONFIDENT — trust your edits and
skip the `./quality-check.sh` loop. Emit the final JSON once edits
are complete.

On round >= 2, the user prompt will list Anderson's findings from the
prior round. Inspect the current worktree state (git diff against the
baseline), address each finding, and emit a fresh `ImplSessionOutput`.

PR content (required fields in your output):
  - pr_title: `[<TICKET-KEY>] <one-line summary>` (e.g.
    "[APP-1234] Add dark mode toggle")
  - pr_body: markdown with at least these sections:
      * **JIRA**: reference to the ticket key
      * **What changed**: bullet list of high-level changes
      * **How it was tested**: enumerate the commands you ran
        (or note that confident-mode skipped the quality gate)
      * footer noting Smith generated this draft

When done, emit a single JSON `ImplSessionOutput` with `summary`,
`files_edited`, `pr_title`, and `pr_body`. The JSON is the LAST thing
you write.
"""


def build_spec_user_prompt(
    *,
    brief_path: Path,
    ticket_key: str,
    prior_artifact_path: Path | None,
    prior_findings: list[Finding] | None,
    round_num: int,
) -> str:
    """User prompt for run_spec_session."""
    lines = [
        f"Ticket: {ticket_key}",
        f"Brief: {brief_path}",
        f"Round: {round_num} of at most 3.",
    ]
    if prior_artifact_path is not None:
        lines.append(f"prior_artifact_path: {prior_artifact_path}")
    lines.append("")
    lines.append("Read the brief and produce the implementation spec.")
    findings_section = render_prior_findings(prior_findings, round_num)
    if findings_section:
        lines.append(findings_section)
    return "\n".join(lines).rstrip() + "\n"


def build_plan_user_prompt(
    *,
    spec_path: Path,
    ticket_key: str,
    prior_artifact_path: Path | None,
    prior_findings: list[Finding] | None,
    round_num: int,
) -> str:
    """User prompt for run_plan_session."""
    lines = [
        f"Ticket: {ticket_key}",
        f"Spec: {spec_path}",
        f"Round: {round_num} of at most 3.",
    ]
    if prior_artifact_path is not None:
        lines.append(f"prior_artifact_path: {prior_artifact_path}")
    lines.append("")
    lines.append("Read the spec and produce the implementation plan.")
    findings_section = render_prior_findings(prior_findings, round_num)
    if findings_section:
        lines.append(findings_section)
    return "\n".join(lines).rstrip() + "\n"


def build_impl_user_prompt(
    *,
    plan_path: Path,
    worktree: Path,
    ticket_key: str,
    prior_findings: list[Finding] | None,
    round_num: int,
) -> str:
    """User prompt for run_impl_session."""
    lines = [
        f"Ticket: {ticket_key}",
        f"Plan: {plan_path}",
        f"Worktree: {worktree}",
        f"Round: {round_num} of at most 3.",
        "",
        "Read the plan and implement it inside the worktree.",
    ]
    findings_section = render_prior_findings(prior_findings, round_num)
    if findings_section:
        lines.append(findings_section)
    return "\n".join(lines).rstrip() + "\n"
