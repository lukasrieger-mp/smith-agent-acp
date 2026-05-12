"""StateStore — the only thing that touches disk for typed state."""
from __future__ import annotations

from pathlib import Path

from smith_acp.state.active_smiths import ActiveSmiths
from smith_acp.state.notification import Notification
from smith_acp.state.pr_fix_round import PrFixRound
from smith_acp.state.watchdog_config import WatchdogConfig


class StateStore:
    """All disk I/O for typed state. One instance per target repo.

    Atomic writes via tmp+rename. The daemon is the single writer for
    every state file, so we don't need cross-process locking — atomic
    rename guarantees readers see a consistent file.
    """

    def __init__(self, target_repo: Path) -> None:
        self._root = target_repo / ".smith"
        self._state = self._root / "state"

    # ─── WatchdogConfig ────────────────────────────────────────────────────

    def load_config(self) -> WatchdogConfig:
        """Load the daemon config. Raises FileNotFoundError if missing."""
        path = self._root / "config.json"
        if not path.exists():
            raise FileNotFoundError(f"missing daemon config at {path}")
        return WatchdogConfig.model_validate_json(path.read_text())

    def save_config(self, value: WatchdogConfig) -> None:
        path = self._root / "config.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        self._atomic_write(path, value.model_dump_json(indent=2))

    # ─── ActiveSmiths ──────────────────────────────────────────────────────

    def load_active_smiths(self) -> ActiveSmiths:
        path = self._state / "active_smiths.json"
        if not path.exists():
            return ActiveSmiths()
        return ActiveSmiths.model_validate_json(path.read_text())

    def save_active_smiths(self, value: ActiveSmiths) -> None:
        path = self._state / "active_smiths.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        self._atomic_write(path, value.model_dump_json(indent=2))

    # ─── PrFixRound (per-PR) ───────────────────────────────────────────────

    def load_pr_fix_round(self, pr_number: int) -> PrFixRound | None:
        path = self._state / "pr_fix_rounds" / f"pr-{pr_number}.json"
        if not path.exists():
            return None
        return PrFixRound.model_validate_json(path.read_text())

    def save_pr_fix_round(self, value: PrFixRound) -> None:
        path = self._state / "pr_fix_rounds" / f"pr-{value.pr_number}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        self._atomic_write(path, value.model_dump_json(indent=2))

    def delete_pr_fix_round(self, pr_number: int) -> None:
        """Idempotent — no-op if file is missing."""
        path = self._state / "pr_fix_rounds" / f"pr-{pr_number}.json"
        path.unlink(missing_ok=True)

    # ─── Notification log (append-only JSONL) ──────────────────────────────

    def append_notification(self, event: Notification) -> None:
        path = self._state / "notifications.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(event.model_dump_json() + "\n")

    # ─── Internals ─────────────────────────────────────────────────────────

    @staticmethod
    def _atomic_write(path: Path, content: str) -> None:
        """Write content to path atomically via tmp + rename."""
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(content)
        tmp.replace(path)
