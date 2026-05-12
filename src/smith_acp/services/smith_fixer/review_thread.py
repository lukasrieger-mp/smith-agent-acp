"""ReviewThread — one unresolved PR review thread the fixer triages."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ReviewThread(BaseModel):
    """One unresolved review thread on a PR.

    Fetched in production from gh GraphQL (Phase 4.x). For Phase 4
    these are constructed directly in tests; the worker only depends
    on this typed shape.
    """
    model_config = ConfigDict(frozen=True, extra="forbid")

    thread_id: str = Field(..., min_length=1)
    path: str = Field(..., min_length=1)
    line: int | None = None
    body: str = Field(..., min_length=1)
    author: str = Field(..., min_length=1)
