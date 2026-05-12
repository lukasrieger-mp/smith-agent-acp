"""Notification — append-only typed log entry."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from smith_acp.state.notification_payload import NotificationPayload


class Notification(BaseModel):
    """Append-only typed log of notifications the daemon received/emitted."""
    model_config = ConfigDict(extra="forbid")

    received_at: datetime
    payload: Annotated[NotificationPayload, Field(discriminator="kind")]
