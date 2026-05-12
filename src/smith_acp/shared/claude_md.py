"""load_claude_md_hierarchy — walk target_repo → worktree collecting CLAUDE.md files.

Worker system prompts concatenate the result. The walk is deliberately
bounded:
  - Starts at `target_repo` (no ascent above it — home-level CLAUDE.md
    is operator preference, not project context)
  - Ends at `worktree` (most-specific override layer)
  - At each level, loads `CLAUDE.md` first (less specific) then
    `CLAUDE.local.md` (gitignored override)
"""
from __future__ import annotations

from pathlib import Path

from smith_acp.shared.claude_md_context import ClaudeMdContext
from smith_acp.shared.claude_md_source import ClaudeMdSource


def load_claude_md_hierarchy(*, worktree: Path, target_repo: Path) -> ClaudeMdContext:
    """Walk target_repo → worktree, returning the loaded hierarchy.

    Raises ValueError if `worktree` is not a descendant of `target_repo`.
    """
    worktree_resolved = worktree.resolve()
    target_resolved = target_repo.resolve()

    if worktree_resolved != target_resolved:
        try:
            worktree_resolved.relative_to(target_resolved)
        except ValueError as e:
            raise ValueError(
                f"worktree {worktree_resolved} is not a descendant of {target_resolved}"
            ) from e

    chain: list[Path] = [target_resolved]
    if worktree_resolved != target_resolved:
        relative = worktree_resolved.relative_to(target_resolved)
        cursor = target_resolved
        for part in relative.parts:
            cursor = cursor / part
            chain.append(cursor)

    sources: list[ClaudeMdSource] = []
    for directory in chain:
        for filename, is_local in (("CLAUDE.md", False), ("CLAUDE.local.md", True)):
            candidate = directory / filename
            if candidate.exists() and candidate.is_file():
                sources.append(ClaudeMdSource(
                    path=candidate,
                    content=candidate.read_text(),
                    is_local=is_local,
                ))

    rendered = "\n\n".join(s.content for s in sources)
    return ClaudeMdContext(sources=sources, rendered=rendered)
