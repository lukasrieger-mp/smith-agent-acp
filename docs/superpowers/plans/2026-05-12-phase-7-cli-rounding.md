# Phase 7 — CLI Rounding Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Flesh out the operator-facing `smith` CLI commands that were stubbed in Phase 2: `smith abort`, `smith doctor`, `smith logs --follow`, `smith list-active --role`, `smith config show`. Leave daemon forking / signal handling (`watchdog start --foreground`, `watchdog stop`, `watchdog restart`) at their Phase 2.x stubs — those require real subprocess engineering beyond Phase 7's scope.

**Architecture:** Each CLI command stays a thin shell over typed core logic. Add a `CancellationRegistry` Protocol so `abort` records a cancellation request the dispatcher can observe between pipeline steps (cooperative cancellation). Real signal-based abort lives in Phase 7.x.

**No external services in tests** — every test exercises the CLI via Typer's `CliRunner` against in-process fakes. No real daemons, sockets, subprocess, gh, or JIRA.

---

## What's in Phase 7 vs deferred to Phase 7.x

**In Phase 7 (this plan):**
- `CancellationRegistry` Protocol + `FileCancellationRegistry` (writes `.smith/state/cancellations/<subject>.json`) + `FakeCancellationRegistry`.
- `cancellation_request.py` typed model (subject, requested_at, reason).
- `smith abort <subject>` — looks up subject in `ActiveSmiths`, writes a cancellation file via `FileCancellationRegistry`, echoes confirmation. Idempotent.
- `Dispatcher` checks the registry between major pipeline steps (cooperative cancellation hook) — adds typed `CancelledByOperatorError` for the smith-impl orchestrator to honour at gate boundaries. Smith-fixer is single-round so we wire abort as a check before dispatch (don't start a new round when subject already has a pending cancellation).
- `smith doctor` extended: checks for stop sentinel, lists active pairs count, pending cancellations, daemon process liveness.
- `smith logs --follow` real streaming — reads existing content, then tails for new lines via `aiofiles`-free `os.read` polling at 200ms interval.
- `smith list-active --role {impl|fixer}` filter.
- `smith config show` — dumps the full WatchdogConfig as JSON.

**Deferred to Phase 7.x:**
- Daemon process forking (`watchdog start --foreground`)
- Signal-based stop (`watchdog stop`)
- `watchdog restart`
- Real ACP-client transport for `abort` (Phase 7.x replaces FileCancellationRegistry with an ACP `DELETE /runs/{id}` call once the daemon is a separate process)

---

## File structure

| File | Responsibility |
|---|---|
| `src/smith_acp/state/cancellation_request.py` | `CancellationRequest` typed model |
| `src/smith_acp/state/state_store.py` | (modify) add `load/save/list/delete cancellations` |
| `src/smith_acp/watchdog/cancellation_registry.py` | `CancellationRegistry` Protocol + `FileCancellationRegistry` + `FakeCancellationRegistry` |
| `src/smith_acp/watchdog/cancelled_by_operator_error.py` | `CancelledByOperatorError` exception |
| `src/smith_acp/watchdog/dispatcher.py` | (modify) inject registry; check before dispatch |
| `src/smith_acp/cli/run_commands.py` | (modify) `abort` implementation |
| `src/smith_acp/cli/inspect_commands.py` | (modify) `doctor`, `logs --follow`, `list_active --role`, `config show` |
| `src/smith_acp/cli/log_tail.py` | `tail_log` async generator (used by `logs --follow`) |

Plus tests under `tests/cli/` and `tests/watchdog/test_cancellation_registry.py`.

---

### Task 1: CancellationRequest typed model

- [ ] **Files**:
  - Create: `src/smith_acp/state/cancellation_request.py`
  - Modify: `src/smith_acp/state/__init__.py` to re-export it
  - Create: `tests/state/test_cancellation_request.py`

- [ ] **Source**:

```python
"""CancellationRequest — operator-issued abort request, persisted to disk."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CancellationRequest(BaseModel):
    """One pending cancellation request for a subject (ticket or PR)."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    subject: str = Field(..., min_length=1)
    requested_at: datetime
    reason: str | None = None
```

- [ ] **Test**:

```python
"""Tests for CancellationRequest."""
from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from smith_acp.state import CancellationRequest


class TestCancellationRequest:
    def test_basic(self) -> None:
        c = CancellationRequest(
            subject="APP-1234",
            requested_at=datetime(2026, 5, 12, tzinfo=UTC),
        )
        assert c.subject == "APP-1234"
        assert c.reason is None

    def test_with_reason(self) -> None:
        c = CancellationRequest(
            subject="891",
            requested_at=datetime.now(UTC),
            reason="operator override",
        )
        assert c.reason == "operator override"

    def test_empty_subject_rejected(self) -> None:
        with pytest.raises(ValidationError):
            CancellationRequest(subject="", requested_at=datetime.now(UTC))

    def test_extra_field_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            CancellationRequest.model_validate({
                "subject": "x",
                "requested_at": "2026-05-12T00:00:00Z",
                "extra": "no",
            })
```

- [ ] **Verify + commit** with subject "Phase 7 P7-T1: CancellationRequest typed model".

---

### Task 2: CancellationRegistry — Protocol + FileCancellationRegistry + Fake

The registry stores per-subject cancellation requests as one JSON file each under `.smith/state/cancellations/<subject>.json`. File-system as event log gives us crash-safety + multi-process visibility (the daemon and the CLI process see the same state).

- [ ] **Files**:
  - Create: `src/smith_acp/watchdog/cancellation_registry.py`
  - Create: `tests/watchdog/test_cancellation_registry.py`

- [ ] **Source**:

```python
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
```

- [ ] **Test**:

```python
"""Tests for CancellationRegistry + FileCancellationRegistry + FakeCancellationRegistry."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.watchdog.cancellation_registry import (
    CancellationRegistry,
    FakeCancellationRegistry,
    FileCancellationRegistry,
)


class TestFileCancellationRegistry:
    def test_request_then_pending(self, tmp_path: Path) -> None:
        reg = FileCancellationRegistry(tmp_path)
        assert reg.is_pending(subject="APP-1") is False
        req = reg.request(subject="APP-1", reason="operator cancel")
        assert req.subject == "APP-1"
        assert req.reason == "operator cancel"
        assert reg.is_pending(subject="APP-1") is True

    def test_list_pending_sorted(self, tmp_path: Path) -> None:
        reg = FileCancellationRegistry(tmp_path)
        reg.request(subject="APP-2")
        reg.request(subject="APP-1")
        all_pending = reg.list_pending()
        assert [r.subject for r in all_pending] == ["APP-1", "APP-2"]

    def test_clear_removes(self, tmp_path: Path) -> None:
        reg = FileCancellationRegistry(tmp_path)
        reg.request(subject="APP-1")
        assert reg.is_pending(subject="APP-1") is True
        reg.clear(subject="APP-1")
        assert reg.is_pending(subject="APP-1") is False

    def test_clear_missing_is_noop(self, tmp_path: Path) -> None:
        reg = FileCancellationRegistry(tmp_path)
        reg.clear(subject="never-existed")   # must not raise

    def test_safe_filename_for_slash_subject(self, tmp_path: Path) -> None:
        """PR subjects can contain '/' — must not break filename mapping."""
        reg = FileCancellationRegistry(tmp_path)
        reg.request(subject="pr/891")
        assert reg.is_pending(subject="pr/891") is True

    def test_protocol_check(self, tmp_path: Path) -> None:
        r: CancellationRegistry = FileCancellationRegistry(tmp_path)
        assert r is not None


class TestFakeCancellationRegistry:
    def test_request_then_pending(self) -> None:
        reg = FakeCancellationRegistry()
        assert reg.is_pending(subject="x") is False
        reg.request(subject="x")
        assert reg.is_pending(subject="x") is True

    def test_clear(self) -> None:
        reg = FakeCancellationRegistry()
        reg.request(subject="x")
        reg.clear(subject="x")
        assert reg.is_pending(subject="x") is False

    def test_list_sorted(self) -> None:
        reg = FakeCancellationRegistry()
        reg.request(subject="b")
        reg.request(subject="a")
        assert [r.subject for r in reg.list_pending()] == ["a", "b"]

    def test_protocol_check(self) -> None:
        r: CancellationRegistry = FakeCancellationRegistry()
        assert r is not None
```

- [ ] **Verify + commit** with subject "Phase 7 P7-T2: CancellationRegistry — Protocol + File + Fake".

---

### Task 3: CancelledByOperatorError + dispatcher integration

The dispatcher consults the registry before dispatch and short-circuits with a typed error. The dispatcher's behaviour change: when `run_implement` or `run_fix_pr` is about to dispatch, it first checks `registry.is_pending(subject=...)`. If pending, return an error outcome (don't dispatch).

- [ ] **Files**:
  - Create: `src/smith_acp/watchdog/cancelled_by_operator_error.py`
  - Modify: `src/smith_acp/watchdog/dispatcher.py` (add registry kwarg + checks)
  - Modify: `tests/watchdog/test_dispatcher.py` (add cancellation tests)

- [ ] **Source** — `cancelled_by_operator_error.py`:

```python
"""CancelledByOperatorError — raised when the registry has a pending request."""
from __future__ import annotations


class CancelledByOperatorError(Exception):
    """Operator requested cancellation; dispatcher refuses to start a new run."""

    def __init__(self, *, subject: str) -> None:
        super().__init__(f"subject {subject!r} has pending cancellation request")
        self.subject = subject
```

- [ ] **Modify `Dispatcher.__init__`** to accept an optional `cancellation_registry: CancellationRegistry | None = None` parameter. Default to None — backwards-compatible for existing call sites.

- [ ] **In `run_implement`**, add at the very top (before `decide_*`):
```python
if (
    self._cancellation_registry is not None
    and self._cancellation_registry.is_pending(subject=ticket_key)
):
    self._cancellation_registry.clear(subject=ticket_key)
    raise CancelledByOperatorError(subject=ticket_key)
```

- [ ] **In `run_fix_pr`**, add the same check with `subject=str(pr_number)`:
```python
if (
    self._cancellation_registry is not None
    and self._cancellation_registry.is_pending(subject=str(pr_number))
):
    self._cancellation_registry.clear(subject=str(pr_number))
    raise CancelledByOperatorError(subject=str(pr_number))
```

- [ ] **Test additions** in `tests/watchdog/test_dispatcher.py`:

```python
@pytest.mark.asyncio
async def test_dispatcher_refuses_when_cancellation_pending_impl(
    self, tmp_path: Path,
) -> None:
    """If a cancellation is queued for the ticket, dispatcher refuses."""
    from smith_acp.watchdog.cancellation_registry import FakeCancellationRegistry
    from smith_acp.watchdog.cancelled_by_operator_error import CancelledByOperatorError

    registry = FakeCancellationRegistry()
    registry.request(subject="APP-1234")
    dispatcher = self._make_dispatcher(tmp_path, registry=registry)
    with pytest.raises(CancelledByOperatorError):
        await dispatcher.run_implement(ticket_key="APP-1234")
    # The cancellation is consumed (one-shot)
    assert registry.is_pending(subject="APP-1234") is False

@pytest.mark.asyncio
async def test_dispatcher_refuses_when_cancellation_pending_fixer(
    self, tmp_path: Path,
) -> None:
    from smith_acp.watchdog.cancellation_registry import FakeCancellationRegistry
    from smith_acp.watchdog.cancelled_by_operator_error import CancelledByOperatorError

    registry = FakeCancellationRegistry()
    registry.request(subject="891")
    dispatcher = self._make_dispatcher(tmp_path, registry=registry)
    with pytest.raises(CancelledByOperatorError):
        await dispatcher.run_fix_pr(pr_number=891, branch="task/x")
```

The implementer should adapt `_make_dispatcher` (or its existing equivalent test helper) to accept the optional registry. Read the existing test_dispatcher.py first to see its structure.

- [ ] **Verify + commit** with subject "Phase 7 P7-T3: dispatcher honours cancellation registry".

---

### Task 4: `smith abort` CLI command

Replace the stubbed `abort` in `cli/run_commands.py`. The command:
1. Constructs `FileCancellationRegistry(Path.cwd())`.
2. Calls `registry.request(subject=subject)`.
3. Echoes confirmation including the file path.

- [ ] **Files**:
  - Modify: `src/smith_acp/cli/run_commands.py` (rewrite `abort`)
  - Create: `tests/cli/test_abort.py`

- [ ] **New `abort`**:

```python
def abort(
    subject: str = typer.Argument(
        ..., help="JIRA ticket key or PR number to cancel.",
    ),
    reason: str | None = typer.Option(
        None, "--reason", help="Optional reason for the cancellation.",
    ),
) -> None:
    """Request cancellation of a running pair.

    Writes a cancellation marker to .smith/state/cancellations/<subject>.json.
    The daemon's dispatcher checks the registry between pipeline steps and at
    dispatch time, refusing new work for the subject and exiting cleanly.
    """
    from smith_acp.watchdog.cancellation_registry import FileCancellationRegistry

    target = Path.cwd()
    registry = FileCancellationRegistry(target)
    req = registry.request(subject=subject, reason=reason)
    typer.echo(f"cancellation requested for {req.subject}")
    if req.reason:
        typer.echo(f"  reason: {req.reason}")
    typer.echo(f"  at: {req.requested_at.isoformat()}")
```

- [ ] **Test** — `tests/cli/test_abort.py`:

```python
"""Tests for `smith abort`."""
from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from smith_acp.cli.main import app
from smith_acp.watchdog.cancellation_registry import FileCancellationRegistry


class TestAbortCommand:
    def test_writes_cancellation(self, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(app, ["abort", "APP-1234"])
        assert result.exit_code == 0
        assert "APP-1234" in result.stdout

        registry = FileCancellationRegistry(tmp_path)
        assert registry.is_pending(subject="APP-1234") is True

    def test_writes_with_reason(self, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(app, ["abort", "891", "--reason", "operator override"])
        assert result.exit_code == 0
        assert "operator override" in result.stdout

        registry = FileCancellationRegistry(tmp_path)
        pending = registry.list_pending()
        assert len(pending) == 1
        assert pending[0].reason == "operator override"

    def test_idempotent(self, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
        """Calling abort twice doesn't error."""
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result1 = runner.invoke(app, ["abort", "x"])
        result2 = runner.invoke(app, ["abort", "x"])
        assert result1.exit_code == 0
        assert result2.exit_code == 0
```

Note: `tests/cli/__init__.py` must exist (empty); check first and create if missing.

- [ ] **Verify + commit** with subject "Phase 7 P7-T4: smith abort command".

---

### Task 5: log tail helper + `smith logs --follow`

- [ ] **Files**:
  - Create: `src/smith_acp/cli/log_tail.py`
  - Modify: `src/smith_acp/cli/inspect_commands.py` (`logs` implementation)
  - Create: `tests/cli/test_log_tail.py`
  - Modify: `tests/cli/test_logs_command.py` (or create new)

- [ ] **Source — `log_tail.py`**:

```python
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
```

- [ ] **Modify `logs` in `inspect_commands.py`**:

```python
def logs(
    follow: bool = typer.Option(False, "--follow", "-f"),
) -> None:
    """Print the daemon log."""
    target = Path.cwd()
    log_path = target / ".smith" / "daemon.log"
    if not log_path.exists():
        typer.echo("no log file", err=True)
        raise typer.Exit(code=1)
    if not follow:
        typer.echo(log_path.read_text())
        return

    from smith_acp.cli.log_tail import tail_log

    try:
        for line in tail_log(log_path):
            typer.echo(line)
    except KeyboardInterrupt:
        return
```

- [ ] **Test — `test_log_tail.py`**:

```python
"""Tests for tail_log."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.cli.log_tail import tail_log


class TestTailLog:
    def test_emits_existing_lines(self, tmp_path: Path) -> None:
        log = tmp_path / "test.log"
        log.write_text("a\nb\nc\n")
        stop_after_drain = {"called": 0}

        def stop_check() -> bool:
            stop_after_drain["called"] += 1
            return stop_after_drain["called"] > 0   # stop immediately after drain

        lines = list(tail_log(
            log,
            stop_check=stop_check,
            poll_interval_seconds=0.001,
        ))
        assert lines == ["a", "b", "c"]

    def test_picks_up_appended_lines(self, tmp_path: Path) -> None:
        log = tmp_path / "test.log"
        log.write_text("a\n")

        consumed: list[str] = []
        stop_counter = {"n": 0}

        def stop_check() -> bool:
            stop_counter["n"] += 1
            if stop_counter["n"] == 1:
                # First poll after drain: append a new line
                with log.open("a") as f:
                    f.write("b\n")
                return False
            return stop_counter["n"] > 5   # bail out

        for line in tail_log(log, stop_check=stop_check, poll_interval_seconds=0.001):
            consumed.append(line)
            if consumed == ["a", "b"]:
                break
        assert consumed == ["a", "b"]

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            list(tail_log(tmp_path / "nope.log", stop_check=lambda: True))
```

- [ ] **Verify + commit** with subject "Phase 7 P7-T5: log_tail helper + smith logs --follow".

---

### Task 6: `smith list-active --role` + `smith config show` + extended `smith doctor`

Three small CLI polish items in one task.

- [ ] **Files**:
  - Modify: `src/smith_acp/cli/inspect_commands.py`
  - Create: `tests/cli/test_inspect_commands.py`

- [ ] **`list_active` modification**: add a `--role` option that filters output to one of `impl` or `fixer`.

```python
def list_active(
    role: str | None = typer.Option(
        None, "--role", help="Filter by role (impl or fixer).",
    ),
) -> None:
    """List currently active worker pairs."""
    target = Path.cwd()
    store = StateStore(target)
    active = store.load_active_smiths()
    pairs = active.pairs
    if role is not None:
        if role not in ("impl", "fixer"):
            typer.echo(f"invalid role {role!r}; expected impl or fixer", err=True)
            raise typer.Exit(code=2)
        pairs = [p for p in pairs if p.role == role]
    if not pairs:
        typer.echo("no active pairs")
        return
    typer.echo(f"{'SMITH':40s} {'ROLE':8s} {'SUBJECT':20s} {'RUN_ID':20s} STARTED")
    for p in pairs:
        typer.echo(
            f"{p.smith_name:40s} {p.role:8s} {p.subject:20s} "
            f"{p.run_id:20s} {p.started_at.isoformat()}"
        )
```

- [ ] **New `config_show` command** in the `config_app`:

```python
@config_app.command("show")
def config_show() -> None:
    """Dump the full daemon config as JSON."""
    target = Path.cwd()
    store = StateStore(target)
    try:
        config = store.load_config()
    except FileNotFoundError:
        typer.echo("no daemon config", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(config.model_dump_json(indent=2))
```

- [ ] **Extended `doctor`**: add checks for the stop sentinel and pending cancellations.

```python
def doctor() -> None:
    """Pre-flight checks."""
    target = Path.cwd()
    issues: list[str] = []
    notes: list[str] = []

    if not target.is_dir():
        issues.append(f"cwd {target} is not a directory")

    store = StateStore(target)
    try:
        store.load_config()
    except FileNotFoundError:
        issues.append(
            f"no daemon config at {target}/.smith/config.json "
            "(run 'config set' to create)"
        )
    except Exception as e:  # noqa: BLE001
        issues.append(f"config invalid: {e}")

    stop_path = target / ".smith" / "STOP"
    if stop_path.exists():
        notes.append(f"stop sentinel present at {stop_path}")

    from smith_acp.watchdog.cancellation_registry import FileCancellationRegistry
    pending = FileCancellationRegistry(target).list_pending()
    if pending:
        notes.append(
            f"{len(pending)} pending cancellation(s): "
            f"{', '.join(p.subject for p in pending)}"
        )

    active = store.load_active_smiths() if not issues else None
    if active is not None and active.count() > 0:
        notes.append(f"{active.count()} active pair(s)")

    if issues:
        for i in issues:
            typer.echo(f"  x {i}", err=True)
        for n in notes:
            typer.echo(f"  - {n}")
        raise typer.Exit(code=1)
    for n in notes:
        typer.echo(f"  - {n}")
    typer.echo("ok")
```

- [ ] **Test — `tests/cli/test_inspect_commands.py`**:

```python
"""Tests for inspect_commands: list-active --role, config show, doctor."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from typer.testing import CliRunner

from smith_acp.cli.main import app
from smith_acp.state import (
    ActiveSmithPair,
    ActiveSmiths,
    StateStore,
    WatchdogConfig,
)
from smith_acp.watchdog.cancellation_registry import FileCancellationRegistry


def _seed_config(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    store.save_config(WatchdogConfig(
        target_repo=tmp_path,
        jira_project_key="APP",
    ))


def _seed_active(tmp_path: Path, *roles: str) -> None:
    store = StateStore(tmp_path)
    pairs = ActiveSmiths()
    for i, r in enumerate(roles):
        pairs.add(ActiveSmithPair(
            smith_name=f"smith-{r}-{i}",
            role=r,  # type: ignore[arg-type]
            subject=f"S-{i}",
            run_id=f"run-{i}",
            started_at=datetime(2026, 5, 12, tzinfo=UTC),
        ))
    store.save_active_smiths(pairs)


class TestListActiveRoleFilter:
    def test_no_filter(self, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
        monkeypatch.chdir(tmp_path)
        _seed_active(tmp_path, "impl", "fixer")
        result = CliRunner().invoke(app, ["list-active"])
        assert result.exit_code == 0
        assert "impl" in result.stdout
        assert "fixer" in result.stdout

    def test_filter_impl(self, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
        monkeypatch.chdir(tmp_path)
        _seed_active(tmp_path, "impl", "fixer")
        result = CliRunner().invoke(app, ["list-active", "--role", "impl"])
        assert result.exit_code == 0
        assert "fixer" not in result.stdout

    def test_invalid_role(self, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
        monkeypatch.chdir(tmp_path)
        _seed_active(tmp_path, "impl")
        result = CliRunner().invoke(app, ["list-active", "--role", "bogus"])
        assert result.exit_code == 2


class TestConfigShow:
    def test_dumps_json(self, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
        monkeypatch.chdir(tmp_path)
        _seed_config(tmp_path)
        result = CliRunner().invoke(app, ["config", "show"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert data["jira_project_key"] == "APP"

    def test_missing_config(self, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(app, ["config", "show"])
        assert result.exit_code == 1


class TestDoctorExtensions:
    def test_reports_stop_sentinel(self, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
        monkeypatch.chdir(tmp_path)
        _seed_config(tmp_path)
        stop = tmp_path / ".smith" / "STOP"
        stop.parent.mkdir(parents=True, exist_ok=True)
        stop.write_text("")
        result = CliRunner().invoke(app, ["doctor"])
        assert result.exit_code == 0
        assert "stop sentinel" in result.stdout

    def test_reports_pending_cancellations(self, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
        monkeypatch.chdir(tmp_path)
        _seed_config(tmp_path)
        FileCancellationRegistry(tmp_path).request(subject="APP-1")
        result = CliRunner().invoke(app, ["doctor"])
        assert result.exit_code == 0
        assert "pending cancellation" in result.stdout

    def test_reports_active_pairs(self, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
        monkeypatch.chdir(tmp_path)
        _seed_config(tmp_path)
        _seed_active(tmp_path, "impl", "fixer")
        result = CliRunner().invoke(app, ["doctor"])
        assert result.exit_code == 0
        assert "active pair" in result.stdout
```

- [ ] **Verify + commit** with subject "Phase 7 P7-T6: list-active --role, config show, extended doctor".

---

### Task 7: Phase-level review

After Tasks 1–6 land:

- [ ] Run full test suite: `uv run pytest -q` — expect 300 + ~22 new tests = ~322. Confirm green.
- [ ] Run `uv run pyright src/ tests/ 2>&1 | tail -5` — clean.
- [ ] Run `uv run ruff check src/ tests/ 2>&1 | tail -3` — clean.
- [ ] Dispatch a phase-level review subagent that checks each of T1–T6 against the plan and verifies the CLI commands work via CliRunner.

---

## Self-review

**Spec coverage**: Phase 7 from the spec is "Flesh out `smith implement / fix / abort / doctor / config get/set`. Several were stubbed in Phase 2." Tasks 1–4 implement abort end-to-end. Task 5 implements `logs --follow`. Task 6 rounds out list-active filtering, config show, and doctor's pre-flight checks. Daemon-process commands (`watchdog start --foreground`, `watchdog stop`, `watchdog restart`) remain Phase 7.x because they need real subprocess engineering.

**No external services**: every test exercises the CLI via Typer's `CliRunner` against fakes, fixtures, or tmp_path. No real daemon, no real subprocess, no socket, no gh, no JIRA.

**Type discipline**: pydantic v2 for every typed data type; Protocol for the registry; custom typed exception `CancelledByOperatorError`; pyright strict throughout.

**Drift-proofing**: cancellation semantics are encoded as a Protocol + file-based registry — no prompt prose, no LLM "remembering" to check. The dispatcher's check is explicit pre-dispatch code.
