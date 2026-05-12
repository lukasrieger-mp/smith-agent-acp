"""NotificationPayload — discriminated union per notification type."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class JiraNewCandidatesPayload(BaseModel):
    """Payload for jira.new_candidates."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["jira.new_candidates"]
    candidate_keys: list[str] = Field(default_factory=lambda: [])


class PrNewCommentsPayload(BaseModel):
    """Payload for pr.new_comments — at least one new unresolved thread on this PR."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["pr.new_comments"]
    pr_number: int = Field(..., gt=0)
    branch: str = Field(..., min_length=1)
    new_thread_ids: list[str] = Field(default_factory=lambda: [])


class StopRequestedPayload(BaseModel):
    """Payload for stop.requested — operator created the STOP marker."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["stop.requested"]


class StopLiftedPayload(BaseModel):
    """Payload for stop.lifted — operator removed the STOP marker."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["stop.lifted"]


NotificationPayload = (
    JiraNewCandidatesPayload
    | PrNewCommentsPayload
    | StopRequestedPayload
    | StopLiftedPayload
)
