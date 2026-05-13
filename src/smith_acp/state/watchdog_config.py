"""WatchdogConfig — daemon-level configuration, read-once at startup."""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class WatchdogConfig(BaseModel):
    """Daemon-level configuration. Read once at startup; immutable thereafter.

    Lives at `<target_repo>/.smith/config.json`. Operator edits via
    `smith config set <key> <value>` (which validates the resulting file
    before writing). Restart-the-daemon to apply changes.
    """
    model_config = ConfigDict(frozen=True, extra="forbid")

    target_repo: Path
    max_concurrent_impl_smiths: int = Field(default=2, ge=1, le=10)
    max_concurrent_fixer_smiths: int = Field(default=2, ge=1, le=10)
    max_fix_rounds: int = Field(default=5, ge=1, le=20)
    jira_project_key: str = Field(..., min_length=1)
    jira_story_points_field: str = "customfield_10026"
    jira_sprint_field: str = "customfield_10020"
    jira_eligible_status: str = "Ready for Development"
    jira_claim_status: str = "In Progress"
    jira_max_story_points: int = Field(default=2, ge=1, le=13)
    polling_minutes: int = Field(default=30, ge=1, le=1440)
