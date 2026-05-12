"""Internal shared pydantic config for protocol message envelopes."""
from __future__ import annotations

from pydantic import ConfigDict

STRICT_CONFIG = ConfigDict(extra="forbid")
