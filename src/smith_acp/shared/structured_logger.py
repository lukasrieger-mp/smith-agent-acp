"""structlog wiring — JSONL output to a file path."""
from __future__ import annotations

import datetime
import logging
from pathlib import Path
from typing import Any

import structlog
from structlog.types import EventDict, WrappedLogger


def _add_timestamp(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    event_dict["timestamp"] = datetime.datetime.now(datetime.UTC).isoformat()
    return event_dict


def configure_logger(log_path: Path) -> None:
    """Configure structlog to emit JSONL records to `log_path`.

    Idempotent: re-configuring with the same path is fine; with a
    different path, subsequent loggers go to the new path. Existing
    handlers on the root logger are removed first so re-configuration
    doesn't double-write.
    """
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_path, mode="a")
    handler.setFormatter(logging.Formatter("%(message)s"))

    root = logging.getLogger()
    for h in root.handlers[:]:
        root.removeHandler(h)
    root.addHandler(handler)
    root.setLevel(logging.INFO)

    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            _add_timestamp,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=False,
    )


def get_logger(name: str) -> Any:
    """Get a structlog BoundLogger by name. `configure_logger` must be called first."""
    return structlog.get_logger(name)
