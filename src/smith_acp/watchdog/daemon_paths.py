"""DaemonPaths — typed access to daemon runtime paths."""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict


class DaemonPaths(BaseModel):
    """All daemon runtime paths derived from `target_repo`."""
    model_config = ConfigDict(frozen=True)

    target_repo: Path

    @property
    def smith_dir(self) -> Path:
        return self.target_repo / ".smith"

    @property
    def socket(self) -> Path:
        return self.smith_dir / "daemon.sock"

    @property
    def pid_file(self) -> Path:
        return self.smith_dir / "daemon.pid"

    @property
    def log_file(self) -> Path:
        return self.smith_dir / "daemon.log"

    @property
    def worker_sockets_dir(self) -> Path:
        return self.smith_dir / "worker-sockets"

    def ensure_dirs(self) -> None:
        """Create .smith/ and worker-sockets/ if missing. Idempotent."""
        self.smith_dir.mkdir(exist_ok=True)
        self.worker_sockets_dir.mkdir(exist_ok=True)
