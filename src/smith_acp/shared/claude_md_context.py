"""ClaudeMdContext — the full concatenated hierarchy ready to inject."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from smith_acp.shared.claude_md_source import ClaudeMdSource


class ClaudeMdContext(BaseModel):
    """The full concatenated hierarchy ready to inject into a worker's system prompt."""
    model_config = ConfigDict(frozen=True)

    sources: list[ClaudeMdSource]
    rendered: str
