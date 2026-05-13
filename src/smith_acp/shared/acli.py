"""acli — small async wrapper for the Atlassian CLI.

Two helpers used by AcliJiraClaimer and AcliJiraCandidateFetcher:
  _run_acli(*args) -> (returncode, stdout, stderr)
  _read_labels(ticket_key) -> list of label strings

Authentication and host config are handled by `acli auth login` —
no JIRA host or token lives in this codebase or WatchdogConfig.
"""
from __future__ import annotations

import asyncio
import json

_ACLI_BINARY = "acli"


async def _run_acli(*args: str) -> tuple[int, str, str]:
    """Run `acli <args>` and return (returncode, stdout, stderr)."""
    proc = await asyncio.create_subprocess_exec(
        _ACLI_BINARY, *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout_bytes, stderr_bytes = await proc.communicate()
    return (
        proc.returncode or 0,
        stdout_bytes.decode("utf-8", errors="replace"),
        stderr_bytes.decode("utf-8", errors="replace"),
    )


async def _read_labels(ticket_key: str) -> list[str]:
    """Return the current labels list for a ticket. Raises on acli failure."""
    rc, stdout, stderr = await _run_acli(
        "jira", "workitem", "view",
        "--key", ticket_key,
        "--fields", "labels",
        "--json",
    )
    if rc != 0:
        raise RuntimeError(
            f"acli view failed (exit {rc}): {stderr.strip()[:500]}"
        )
    payload = json.loads(stdout)
    labels = payload.get("fields", {}).get("labels") or []
    if not isinstance(labels, list):
        raise RuntimeError(f"unexpected labels payload: {labels!r}")
    return [str(label) for label in labels]
