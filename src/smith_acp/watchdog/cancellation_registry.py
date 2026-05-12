"""CancellationRegistry — operator-issued abort requests.

Tracks per-subject cancellation requests. The CLI's `smith abort` writes
into the registry; the dispatcher checks the registry between pipeline
steps and at dispatch time. File-backed so the daemon and the CLI process
can share state without IPC.
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from smith_acp.state.cancellation_request import CancellationRequest


def _safe_filename(subject: str) -> str:
    """Map a subject to a filesystem-safe filename (slashes → underscores)."""
    return subject.replace("/", "_").replace(":", "_")


class CancellationRegistry(Protocol):
    """Operator-issued cancellation request store."""

    def request(self, *, subject: str, reason: str | None = None) -> CancellationRequest: ...
    def is_pending(self, *, subject: str) -> bool: ...
    def list_pending(self) -> list[CancellationRequest]: ...
    def clear(self, *, subject: str) -> None: ...


class FileCancellationRegistry:
    """Production CancellationRegistry — one JSON file per subject on disk."""

    def __init__(self, target_repo: Path) -> None:
        self._root = target_repo / ".smith" / "state" / "cancellations"

    def _path(self, subject: str) -> Path:
        return self._root / f"{_safe_filename(subject)}.json"

    def request(self, *, subject: str, reason: str | None = None) -> CancellationRequest:
        req = CancellationRequest(
            subject=subject,
            requested_at=datetime.now(UTC),
            reason=reason,
        )
        self._root.mkdir(parents=True, exist_ok=True)
        path = self._path(subject)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(req.model_dump_json(indent=2))
        tmp.replace(path)
        return req

    def is_pending(self, *, subject: str) -> bool:
        return self._path(subject).exists()

    def list_pending(self) -> list[CancellationRequest]:
        if not self._root.exists():
            return []
        out: list[CancellationRequest] = []
        for p in sorted(self._root.glob("*.json")):
            out.append(CancellationRequest.model_validate_json(p.read_text()))
        return out

    def clear(self, *, subject: str) -> None:
        self._path(subject).unlink(missing_ok=True)


class FakeCancellationRegistry:
    """Test double — in-memory CancellationRegistry."""

    def __init__(self) -> None:
        self._pending: dict[str, CancellationRequest] = {}

    def request(self, *, subject: str, reason: str | None = None) -> CancellationRequest:
        req = CancellationRequest(
            subject=subject,
            requested_at=datetime.now(UTC),
            reason=reason,
        )
        self._pending[subject] = req
        return req

    def is_pending(self, *, subject: str) -> bool:
        return subject in self._pending

    def list_pending(self) -> list[CancellationRequest]:
        return sorted(self._pending.values(), key=lambda r: r.subject)

    def clear(self, *, subject: str) -> None:
        self._pending.pop(subject, None)
