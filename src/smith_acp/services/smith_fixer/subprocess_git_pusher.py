"""SubprocessGitPusher — production GitPusher backed by `git push`."""
from __future__ import annotations

import asyncio
from pathlib import Path

from smith_acp.services.smith_fixer.git_pusher import PushOutcome


class SubprocessGitPusher:
    """Production GitPusher — shells out to `git push origin <branch>`.

    Uses --porcelain output for deterministic parsing of pushed refspecs.
    """

    async def push(self, *, worktree: Path, branch: str) -> PushOutcome:
        proc = await asyncio.create_subprocess_exec(
            "git", "push", "--porcelain", "origin", branch,
            cwd=str(worktree),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_bytes, stderr_bytes = await proc.communicate()
        stdout = stdout_bytes.decode("utf-8", errors="replace")
        stderr = stderr_bytes.decode("utf-8", errors="replace")
        if proc.returncode != 0:
            return PushOutcome(
                success=False,
                error_message=(stderr or stdout).strip(),
            )
        # --porcelain lines start with:
        #   '=' = up-to-date (no new commits)
        #   '*' = new branch
        #   ' ' = fast-forward
        #   '+' = forced update
        # Count any non-'=' line as evidence of a pushed refspec.
        commits_pushed = sum(
            1 for line in stdout.splitlines()
            if line and not line.startswith("=") and not line.startswith("Done")
        )
        return PushOutcome(success=True, commits_pushed=commits_pushed)
