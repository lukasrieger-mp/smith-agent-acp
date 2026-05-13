"""SubprocessFixApplier — production FixApplier.

Uses claude_agent_sdk.query (with Edit/Write tools enabled) to apply
the code edit for one ReviewThread, then runs quality-check.sh in the
worktree to validate.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import claude_agent_sdk
from claude_agent_sdk import ClaudeAgentOptions

from smith_acp.services.smith_fixer.fix_applier import FixOutcome
from smith_acp.services.smith_fixer.review_thread import ReviewThread

_FIX_SYSTEM_PROMPT = (
    "You are Smith, applying one PR review finding. "
    "Read the existing code at the indicated path and line, then make "
    "the smallest edit that addresses the reviewer's concern. Use the "
    "Edit tool. Do not modify unrelated code. After the edit, output "
    "a one-line summary of what you changed."
)


class SubprocessFixApplier:
    """Production FixApplier — claude-agent-sdk + quality-check.sh."""

    def __init__(
        self,
        *,
        model: str = "claude-opus-4-7",
        quality_check_path: str = "./quality-check.sh",
    ) -> None:
        self._model = model
        self._quality_check_path = quality_check_path

    async def apply(
        self,
        *,
        thread: ReviewThread,
        worktree: Path,
    ) -> FixOutcome:
        # 1. Have Claude apply the edit
        line_suffix = f":{thread.line}" if thread.line else ""
        user_prompt = (
            f"Apply the following review finding from {thread.author}:\n\n"
            f"File: {thread.path}{line_suffix}\n"
            f"Comment: {thread.body}\n\n"
            "Make the minimal edit. Use the Edit tool."
        )
        options = ClaudeAgentOptions(
            system_prompt=_FIX_SYSTEM_PROMPT,
            model=self._model,
            tools=["Read", "Edit", "Write", "Grep"],
            cwd=str(worktree),
        )
        try:
            async for _msg in claude_agent_sdk.query(prompt=user_prompt, options=options):
                pass
        except Exception as e:
            return FixOutcome(
                success=False,
                quality_check_passed=False,
                error_message=f"claude-agent-sdk query failed: {e}",
            )

        # 2. Run quality check
        result = subprocess.run(
            [self._quality_check_path],
            cwd=str(worktree),
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            return FixOutcome(
                success=False,
                quality_check_passed=False,
                error_message=(
                    f"quality-check.sh failed (exit {result.returncode}): "
                    f"{(result.stderr or result.stdout).strip()[:500]}"
                ),
            )

        return FixOutcome(success=True, quality_check_passed=True)
