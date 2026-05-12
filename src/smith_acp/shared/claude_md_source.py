"""ClaudeMdSource — one CLAUDE.md (or CLAUDE.local.md) file in the loaded hierarchy."""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict


class ClaudeMdSource(BaseModel):
    """One CLAUDE.md (or CLAUDE.local.md) file in the loaded hierarchy."""
    model_config = ConfigDict(frozen=True)

    path: Path
    content: str
    is_local: bool
