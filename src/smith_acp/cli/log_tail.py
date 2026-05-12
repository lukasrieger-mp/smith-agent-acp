"""Synchronous file tailer for `smith logs --follow`.

Reads the existing file content, then loops polling for appended lines.
Yields one decoded line per iteration. The caller is responsible for
stopping (Ctrl+C / typer.Exit). Keeps logic deterministic so the test
can drive it via a stop callback rather than KeyboardInterrupt.
"""
from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from pathlib import Path


def tail_log(
    path: Path,
    *,
    stop_check: Callable[[], bool] | None = None,
    poll_interval_seconds: float = 0.2,
) -> Iterator[str]:
    """Yield lines from `path`; after EOF, poll for appended lines.

    Stops when `stop_check()` returns True. If stop_check is None, runs
    until interrupted.
    """
    if not path.exists():
        raise FileNotFoundError(f"log file does not exist: {path}")

    with path.open("r") as f:
        # Initial drain
        for line in f:
            if line.endswith("\n"):
                yield line.rstrip("\n")
            else:
                yield line

        # Follow
        while True:
            if stop_check is not None and stop_check():
                return
            line = f.readline()
            if line:
                if line.endswith("\n"):
                    yield line.rstrip("\n")
                else:
                    yield line
                continue
            time.sleep(poll_interval_seconds)
