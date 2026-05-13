"""smith-fixer worker handler.

Layers:
  - parse_github_origin(url): pure URL→(owner, repo) parser, testable
  - run_smith_fixer(input, deps): orchestration — fetch threads, call
    smith_fixer_run. No ACP transport concerns.
  - register_smith_fixer(server): acp-sdk registrar.

Post-run thread resolution + summary comment posting are NOT in this
phase — see the design spec's "Out of scope" note.
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path

from acp_sdk.models import Message, MessagePart
from acp_sdk.server import Server

from smith_acp.protocol import FixerOutcome, FixPrRoundInput
from smith_acp.services.smith_fixer.run import smith_fixer_run
from smith_acp.state import StateStore
from smith_acp.worker.deps import SmithFixerDeps, build_smith_fixer_deps

_HTTPS_RE = re.compile(r"^https://github\.com/([^/]+)/([^/.]+)(?:\.git)?/?$")
_SSH_RE = re.compile(r"^git@github\.com:([^/]+)/([^/.]+)(?:\.git)?$")


def parse_github_origin(url: str) -> tuple[str, str]:
    """Parse `owner`, `repo` from a GitHub remote URL. Raises if not GitHub."""
    url = url.strip()
    m = _HTTPS_RE.match(url) or _SSH_RE.match(url)
    if not m:
        raise ValueError(f"not a GitHub remote URL: {url!r}")
    return m.group(1), m.group(2)


async def _origin_url(worktree: Path) -> str:
    """Run `git remote get-url origin` in the worktree."""
    proc = await asyncio.create_subprocess_exec(
        "git", "remote", "get-url", "origin",
        cwd=str(worktree),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout_bytes, stderr_bytes = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(
            f"git remote get-url origin failed (exit {proc.returncode}): "
            f"{stderr_bytes.decode(errors='replace').strip()[:500]}"
        )
    return stdout_bytes.decode("utf-8", errors="replace").strip()


async def run_smith_fixer(
    *,
    input: FixPrRoundInput,
    deps: SmithFixerDeps,
) -> FixerOutcome:
    """Orchestrate one smith-fixer run."""
    origin = await _origin_url(input.worktree)
    owner, repo = parse_github_origin(origin)
    threads = await deps.fetcher.fetch(
        owner=owner, repo=repo, pr_number=input.pr_number,
    )
    return await smith_fixer_run(
        input=input,
        llm=deps.llm,
        threads=threads,
        anderson_factory=deps.anderson_factory,
        pusher=deps.pusher,
    )


def register_smith_fixer(server: Server) -> None:
    @server.agent(name="smith-fixer")  # pyright: ignore[reportUntypedFunctionDecorator]
    async def smith_fixer_agent(input: list[Message]) -> Message:  # pyright: ignore[reportUnusedFunction]
        raw = input[0].parts[0].content or ""
        typed_input = FixPrRoundInput.model_validate_json(raw)
        config = StateStore(typed_input.target_repo).load_config()
        deps = build_smith_fixer_deps(config)
        outcome = await run_smith_fixer(input=typed_input, deps=deps)
        return Message(
            role="agent",
            parts=[MessagePart(content=outcome.model_dump_json())],
        )
