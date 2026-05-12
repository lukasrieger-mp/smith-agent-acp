"""find_daemon_socket — walk cwd up to find the nearest .smith/daemon.sock."""
from __future__ import annotations

from pathlib import Path


def find_daemon_socket(*, start: Path) -> Path | None:
    """Walk from `start` toward the filesystem root, returning the first
    .smith/daemon.sock we find that is an actual Unix domain socket.

    Used by every CLI command except `watchdog start`.
    """
    for candidate in (start, *start.parents):
        sock = candidate / ".smith" / "daemon.sock"
        if sock.exists() and sock.is_socket():
            return sock
    return None
