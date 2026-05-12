"""compute_next_interval — pure cadence math for the pr-comments poller.

While there's pending fixer activity (recent emit), poll at the fast
interval (60s). After N quiet cycles, scale up to the slow interval
(30min). A "kick" file forces an immediate cycle (sleep=0).

| activity              | quiet_cycles | next_interval_seconds |
|-----------------------|--------------|-----------------------|
| kick file present     | reset to 0   | 0  (immediate)        |
| just emitted          | reset to 0   | 60                    |
| quiet                 | 1..3         | 60                    |
| quiet                 | 4..9         | 300                   |
| quiet                 | 10+          | 1800                  |
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

_FAST_SECONDS = 60
_MEDIUM_SECONDS = 300
_SLOW_SECONDS = 1800
_FAST_QUIET_LIMIT = 3
_MEDIUM_QUIET_LIMIT = 9


class CadenceUpdate(BaseModel):
    """Result of one cadence decision."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    next_interval_seconds: int
    next_quiet_cycles: int


def compute_next_interval(
    *,
    kick_present: bool,
    just_emitted: bool,
    quiet_cycles: int,
) -> CadenceUpdate:
    """Pure function: produce the next interval + updated quiet counter."""
    if kick_present:
        return CadenceUpdate(next_interval_seconds=0, next_quiet_cycles=0)
    if just_emitted:
        return CadenceUpdate(next_interval_seconds=_FAST_SECONDS, next_quiet_cycles=0)

    new_quiet = quiet_cycles + 1
    if new_quiet <= _FAST_QUIET_LIMIT:
        seconds = _FAST_SECONDS
    elif new_quiet <= _MEDIUM_QUIET_LIMIT:
        seconds = _MEDIUM_SECONDS
    else:
        seconds = _SLOW_SECONDS
    return CadenceUpdate(next_interval_seconds=seconds, next_quiet_cycles=new_quiet)
