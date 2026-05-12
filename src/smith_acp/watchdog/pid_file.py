"""PidFile — daemon process tracking."""
from __future__ import annotations

import os
from pathlib import Path


class PidFile:
    """A pid file on disk. Methods are concurrency-naive (single-writer)."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def write(self, pid: int) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(str(pid))

    def read(self) -> int | None:
        """Return the pid, or None if the file is missing or unparseable."""
        if not self._path.exists():
            return None
        try:
            return int(self._path.read_text().strip())
        except (ValueError, OSError):
            return None

    def remove(self) -> None:
        """Idempotent — no-op if the file is missing."""
        self._path.unlink(missing_ok=True)

    def is_alive(self) -> bool:
        """True iff the pidfile exists, content is a pid, and that pid is a live process."""
        pid = self.read()
        if pid is None:
            return False
        try:
            os.kill(pid, 0)
            return True
        except (OSError, ProcessLookupError):
            return False
