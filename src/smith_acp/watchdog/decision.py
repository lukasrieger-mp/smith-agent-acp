"""Decision — type alias union over the three decision shapes."""
from __future__ import annotations

from smith_acp.watchdog.dispatch import Dispatch
from smith_acp.watchdog.escalate import Escalate
from smith_acp.watchdog.skip import Skip

type Decision = Dispatch | Skip | Escalate
"""Every policy function returns one of these. The dispatcher matches exhaustively."""
