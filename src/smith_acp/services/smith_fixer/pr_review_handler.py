"""pr_review_handler — runs Smith's holistic PR-review agentic session.

Two entry points share one system prompt:

- ``run_smith_pr_review`` — primary session. Smith receives all unresolved
  threads, classifies + edits holistically, runs ``./quality-check.sh``
  inside the session until it passes, and returns a ``PrReviewReport``.
- ``run_smith_overrule_fix`` — secondary session triggered when Anderson
  overrules dismissals. Smith fixes the listed threads (and re-runs
  ``./quality-check.sh`` to keep the worktree clean).

Tool/plugin access is left to the SDK defaults — the system prompt
STRONGLY RECOMMENDS skills/tools without restricting anything.
"""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from smith_acp.protocol import PrReviewReport
from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.shared.llm_client import LlmClient


_SMITH_FIXER_SYSTEM_PROMPT = """\
You are Smith, addressing reviewer feedback on a pull request.

You will receive a list of unresolved review threads. For each thread,
decide one of:
  - "fix": real, applicable, worth changing code for
  - "dismiss-not-applicable": the comment misreads code or refers to
    unrelated work
  - "dismiss-not-worth-it": technically valid but the fix would regress
    idiomatic design, code size, or reader cognition

CRITICAL guidance:
  - Default to "fix" when in doubt. Anderson validates dismissals
    separately; over-dismissing wastes everyone's time.
  - If multiple threads share a root cause, prefer ONE holistic
    refactor over multiple isolated edits. Capture the shared cause in
    the `summary` field and reference it in each thread's reasoning.
  - You have full Claude Code tool access and every installed plugin/
    skill. STRONGLY RECOMMENDED: use Read/Grep/Glob to understand the
    code first, then Edit/Write for changes. You may also use any other
    tool or skill that helps.

Quality gate (do this inside this session — there is no separate
quality-check step afterward):
  - After your edits, run `./quality-check.sh` via Bash from the
    worktree root.
  - If it fails, fix the breakage and re-run. Iterate until it passes.
  - Only emit your final JSON report once `./quality-check.sh` exits 0.
  - If the script is missing, skip this step.

When you are done with all edits and the quality gate is clean, output a
single JSON object matching the PrReviewReport schema. The JSON is the
LAST thing you write — no prose or commentary after it.
"""


async def run_smith_pr_review(
    *,
    threads: Sequence[ReviewThread],
    worktree: Path,
    llm: LlmClient,
) -> PrReviewReport:
    """Smith's primary fixer session — classify + edit holistically."""
    user_prompt = _format_threads(threads)
    return await llm.run_agentic_session(
        system=_SMITH_FIXER_SYSTEM_PROMPT,
        user=user_prompt,
        cwd=worktree,
        output_type=PrReviewReport,
    )


async def run_smith_overrule_fix(
    *,
    threads_to_fix: Sequence[ReviewThread],
    worktree: Path,
    llm: LlmClient,
) -> PrReviewReport:
    """Second Smith session — Anderson overruled these dismissals; fix them."""
    user_prompt = (
        "Anderson overruled the following dismissals. You must now fix each. "
        "Make the edits using Edit/Write, re-run ./quality-check.sh until it "
        "passes, then output a JSON PrReviewReport describing what changed.\n\n"
        + _format_threads(threads_to_fix)
    )
    return await llm.run_agentic_session(
        system=_SMITH_FIXER_SYSTEM_PROMPT,
        user=user_prompt,
        cwd=worktree,
        output_type=PrReviewReport,
    )


def _format_threads(threads: Sequence[ReviewThread]) -> str:
    if not threads:
        return "No unresolved review threads."
    lines = ["Unresolved review threads:", ""]
    for t in threads:
        line_suffix = f":{t.line}" if t.line is not None else ""
        lines.append(
            f"- thread_id={t.thread_id}\n"
            f"  file={t.path}{line_suffix}\n"
            f"  author={t.author}\n"
            f"  body: {t.body}"
        )
    lines.append("")
    lines.append(
        "Classify each thread, make any edits, run ./quality-check.sh inside "
        "this session until it passes, then output the JSON report."
    )
    return "\n".join(lines)
