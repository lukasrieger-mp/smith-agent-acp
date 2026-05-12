"""Daemon — in-process orchestrator.

Loads config, configures logging, constructs Dispatcher + WatchdogServer,
manages pid file + socket lifecycle. The CLI's `watchdog start` forks
this; tests run it in-process.

Phase 2 daemon does NOT bind the UDS — that's Phase 2.x where we wire
acp-sdk's Server.run(uds=..., self_registration=False). For now:
start() initialises the in-memory dispatcher + server and writes the
pid file; stop() removes the pid file (and the socket if any).
"""
from __future__ import annotations

import os
from pathlib import Path

from smith_acp.shared import configure_logger
from smith_acp.state import StateStore
from smith_acp.watchdog.daemon_paths import DaemonPaths
from smith_acp.watchdog.dispatcher import Dispatcher
from smith_acp.watchdog.pid_file import PidFile
from smith_acp.watchdog.server import WatchdogServer
from smith_acp.watchdog.worker_spawner import WorkerSpawner


class Daemon:
    """One per process. Owns the dispatcher, server, and runtime files."""

    def __init__(
        self,
        *,
        target_repo: Path,
        spawner: WorkerSpawner,
    ) -> None:
        self._paths = DaemonPaths(target_repo=target_repo)
        self._spawner = spawner
        self._pid_file = PidFile(self._paths.pid_file)
        self._store = StateStore(target_repo)
        self._config = self._store.load_config()
        self.dispatcher: Dispatcher | None = None
        self.server: WatchdogServer | None = None

    async def start(self) -> None:
        """Initialise dispatcher + server, write pid file."""
        self._paths.ensure_dirs()
        configure_logger(self._paths.log_file)

        self.dispatcher = Dispatcher(
            config=self._config,
            store=self._store,
            spawner=self._spawner,
        )
        self.server = WatchdogServer(
            dispatcher=self.dispatcher,
            socket_path=self._paths.socket,
        )
        self._pid_file.write(os.getpid())

    async def stop(self) -> None:
        """Clean up runtime files. Idempotent."""
        self._pid_file.remove()
        self._paths.socket.unlink(missing_ok=True)
        self.dispatcher = None
        self.server = None
