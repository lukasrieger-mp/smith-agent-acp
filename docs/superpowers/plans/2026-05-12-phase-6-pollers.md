# Phase 6 — Pollers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Implement three async pollers — `jira`, `pr_comments`, `stop_sentinel` — that run as long-lived tasks inside the daemon and emit typed `Notification` events to a shared async queue. The daemon's dispatcher consumes that queue and routes notifications to the appropriate policy function.

**Architecture:** Each poller is a small class with a single `async run(stop_event: asyncio.Event)` method. External I/O (gh GraphQL, JIRA REST, filesystem watching) lives behind Protocol-injected adapters so tests don't reach external services. Pollers `await asyncio.sleep(interval)` between cycles and exit cleanly when `stop_event.is_set()`. They publish notifications via an injected `NotificationSink` Protocol — production wires it to the daemon's `asyncio.Queue`; tests use `FakeNotificationSink` that records emitted notifications.

**No external services in tests** — every external surface (gh, JIRA, filesystem polling timing) is Protocol-injected with Fake variants. Tests construct synthetic candidate lists, drive the poller for one cycle, assert on emitted notifications.

---

## What's in Phase 6 vs deferred to Phase 6.x

**In Phase 6 (this plan):**
- Typed notification payload models (`JiraNewCandidatesPayload`, `PrNewCommentsPayload`, `StopRequestedPayload`, `StopLiftedPayload`) — replacing the current `payload: dict[str, Any]` on `Notification`.
- `NotificationSink` Protocol + `FakeNotificationSink` (records emits).
- `JiraCandidateFetcher` Protocol + `FakeJiraCandidateFetcher` (returns canned candidate keys).
- `PrCommentsFetcher` Protocol + `FakePrCommentsFetcher` (returns canned unresolved thread IDs per PR).
- `StopFileWatcher` Protocol + `FakeStopFileWatcher` (drives stop file presence transitions).
- `JiraPoller` — periodic candidate scan, emits `jira.new_candidates` when the candidate set changes.
- `PrCommentsPoller` — per-PR cadence (60s active, scales to 30min while quiet), respects a "kick" marker file, emits `pr.new_comments` when new unresolved threads appear.
- `StopSentinelPoller` — watches `.smith/STOP` marker; emits `stop.requested` on transition to present, `stop.lifted` on transition to absent.
- Cadence math as a pure function (`compute_next_interval`) — same drift-proofing rationale as smith-fixer's outcome matrix.
- Integration smoke test exercising one cycle of each poller against a `FakeNotificationSink`.

**Deferred to Phase 6.x** (Protocol-injected so contracts are typed):
- `JiraCandidateFetcher` production impl (`gh` + JIRA REST or atlassian-python-api).
- `PrCommentsFetcher` production impl (`gh api graphql` for review threads).
- `StopFileWatcher` production impl (`os.path.exists` polling — already trivial, can be Phase 6 if desired; we keep it Protocol-stubbed for symmetry and testability).
- Daemon-side wiring: spawning these as `asyncio.Task` from `daemon.py` and consuming the queue. That belongs in a later "daemon wiring" pass alongside Phase 7 CLI rounding.

---

## File structure

| File | Responsibility |
|---|---|
| `src/smith_acp/state/notification_payload.py` | `NotificationPayload` discriminated union + per-type payload classes |
| `src/smith_acp/state/notification.py` | (modify) replace `payload: dict[str, Any]` with typed `NotificationPayload` |
| `src/smith_acp/watchdog/pollers/__init__.py` | Package marker |
| `src/smith_acp/watchdog/pollers/notification_sink.py` | `NotificationSink` Protocol + `FakeNotificationSink` |
| `src/smith_acp/watchdog/pollers/cadence.py` | `compute_next_interval` pure function |
| `src/smith_acp/watchdog/pollers/jira_candidate_fetcher.py` | `JiraCandidateFetcher` Protocol + `FakeJiraCandidateFetcher` |
| `src/smith_acp/watchdog/pollers/pr_comments_fetcher.py` | `PrCommentsFetcher` Protocol + `FakePrCommentsFetcher` + `PrThreadsSnapshot` |
| `src/smith_acp/watchdog/pollers/stop_file_watcher.py` | `StopFileWatcher` Protocol + `FakeStopFileWatcher` |
| `src/smith_acp/watchdog/pollers/jira_poller.py` | `JiraPoller` async runner |
| `src/smith_acp/watchdog/pollers/pr_comments_poller.py` | `PrCommentsPoller` async runner |
| `src/smith_acp/watchdog/pollers/stop_sentinel_poller.py` | `StopSentinelPoller` async runner |

Plus tests under `tests/watchdog/pollers/`.

---

### Task 1: Typed NotificationPayload + Notification migration

The current `Notification.payload` is `dict[str, Any]` — fine for Phase 0, but the pollers will emit structured payloads. Migrate to a discriminated union before building the pollers.

- [ ] **Files**:
  - Create: `src/smith_acp/state/notification_payload.py`
  - Modify: `src/smith_acp/state/notification.py`
  - Create: `tests/state/test_notification_payload.py`
  - Modify (if needed): `src/smith_acp/state/__init__.py` to export the new payload union

- [ ] **Source — `notification_payload.py`**:

```python
"""NotificationPayload — discriminated union per notification type."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class JiraNewCandidatesPayload(BaseModel):
    """Payload for jira.new_candidates."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["jira.new_candidates"]
    candidate_keys: list[str] = Field(default_factory=lambda: [])


class PrNewCommentsPayload(BaseModel):
    """Payload for pr.new_comments — at least one new unresolved thread on this PR."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["pr.new_comments"]
    pr_number: int = Field(..., gt=0)
    branch: str = Field(..., min_length=1)
    new_thread_ids: list[str] = Field(default_factory=lambda: [])


class StopRequestedPayload(BaseModel):
    """Payload for stop.requested — operator created the STOP marker."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["stop.requested"]


class StopLiftedPayload(BaseModel):
    """Payload for stop.lifted — operator removed the STOP marker."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["stop.lifted"]


NotificationPayload = (
    JiraNewCandidatesPayload
    | PrNewCommentsPayload
    | StopRequestedPayload
    | StopLiftedPayload
)
```

- [ ] **Modify `notification.py`** to:

```python
"""Notification — append-only typed log entry."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from smith_acp.state.notification_payload import NotificationPayload


class Notification(BaseModel):
    """Append-only typed log of notifications the daemon received/emitted."""
    model_config = ConfigDict(extra="forbid")

    received_at: datetime
    payload: Annotated[NotificationPayload, Field(discriminator="kind")]
```

Note: the discriminator is now `kind` (on the payload), not `type` on the Notification — this matches pydantic v2's discriminated-union idiom. The Notification's `.type` accessor is gone; callers go through `.payload.kind`.

- [ ] **Test — `test_notification_payload.py`**:

```python
"""Tests for NotificationPayload discriminated union."""
from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from smith_acp.state.notification import Notification
from smith_acp.state.notification_payload import (
    JiraNewCandidatesPayload,
    PrNewCommentsPayload,
    StopLiftedPayload,
    StopRequestedPayload,
)


class TestPayloadShapes:
    def test_jira_payload(self) -> None:
        p = JiraNewCandidatesPayload(kind="jira.new_candidates", candidate_keys=["APP-1"])
        assert p.kind == "jira.new_candidates"

    def test_pr_payload(self) -> None:
        p = PrNewCommentsPayload(
            kind="pr.new_comments",
            pr_number=891,
            branch="task/x",
            new_thread_ids=["PRRT_x"],
        )
        assert p.pr_number == 891

    def test_stop_requested_payload(self) -> None:
        p = StopRequestedPayload(kind="stop.requested")
        assert p.kind == "stop.requested"

    def test_stop_lifted_payload(self) -> None:
        p = StopLiftedPayload(kind="stop.lifted")
        assert p.kind == "stop.lifted"


class TestNotificationWithDiscriminator:
    def test_round_trip_jira(self) -> None:
        n = Notification(
            received_at=datetime.now(UTC),
            payload=JiraNewCandidatesPayload(
                kind="jira.new_candidates", candidate_keys=["APP-1"],
            ),
        )
        as_json = n.model_dump_json()
        decoded = Notification.model_validate_json(as_json)
        assert isinstance(decoded.payload, JiraNewCandidatesPayload)
        assert decoded.payload.candidate_keys == ["APP-1"]

    def test_round_trip_pr(self) -> None:
        n = Notification(
            received_at=datetime.now(UTC),
            payload=PrNewCommentsPayload(
                kind="pr.new_comments",
                pr_number=42, branch="b",
                new_thread_ids=["PRRT_a"],
            ),
        )
        decoded = Notification.model_validate_json(n.model_dump_json())
        assert isinstance(decoded.payload, PrNewCommentsPayload)

    def test_round_trip_stop_requested(self) -> None:
        n = Notification(
            received_at=datetime.now(UTC),
            payload=StopRequestedPayload(kind="stop.requested"),
        )
        decoded = Notification.model_validate_json(n.model_dump_json())
        assert isinstance(decoded.payload, StopRequestedPayload)

    def test_invalid_discriminator_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Notification.model_validate({
                "received_at": datetime.now(UTC).isoformat(),
                "payload": {"kind": "not-a-real-kind"},
            })
```

- [ ] **Update `src/smith_acp/state/__init__.py`** to also export the payload classes + union. Read the file first; add imports and `__all__` entries alphabetically.

- [ ] **Verify**: existing 253 tests still pass (no usage of `notification.type` elsewhere — verify with `grep -rn "notification.type\|\.payload\[" src/ tests/`).

- [ ] **Commit** with subject "Phase 6 P6-T1: typed NotificationPayload + Notification migration".

---

### Task 2: NotificationSink Protocol + FakeNotificationSink

- [ ] **Files**: `src/smith_acp/watchdog/pollers/__init__.py` (empty), `src/smith_acp/watchdog/pollers/notification_sink.py`, `tests/watchdog/__init__.py` (if missing), `tests/watchdog/pollers/__init__.py` (empty), `tests/watchdog/pollers/test_notification_sink.py`

- [ ] **Source**:

```python
"""NotificationSink — pollers emit typed notifications via this Protocol.

Production: wraps an asyncio.Queue the dispatcher reads from. Tests use
FakeNotificationSink which records emissions in-memory.
"""
from __future__ import annotations

from typing import Protocol

from smith_acp.state.notification import Notification


class NotificationSink(Protocol):
    """Where pollers publish their notifications."""

    async def emit(self, notification: Notification) -> None: ...


class FakeNotificationSink:
    """Test double. Records every emit so tests can assert on the sequence."""

    def __init__(self) -> None:
        self.emitted: list[Notification] = []

    async def emit(self, notification: Notification) -> None:
        self.emitted.append(notification)
```

- [ ] **Test**:

```python
"""Tests for NotificationSink + FakeNotificationSink."""
from __future__ import annotations

from datetime import UTC, datetime

import pytest

from smith_acp.state.notification import Notification
from smith_acp.state.notification_payload import StopRequestedPayload
from smith_acp.watchdog.pollers.notification_sink import (
    FakeNotificationSink,
    NotificationSink,
)


class TestFakeNotificationSink:
    @pytest.mark.asyncio
    async def test_records_emissions(self) -> None:
        sink = FakeNotificationSink()
        n = Notification(
            received_at=datetime.now(UTC),
            payload=StopRequestedPayload(kind="stop.requested"),
        )
        await sink.emit(n)
        assert sink.emitted == [n]

    def test_protocol_check(self) -> None:
        s: NotificationSink = FakeNotificationSink()
        assert s is not None
```

- [ ] **Verify + commit** with subject "Phase 6 P6-T2: NotificationSink Protocol + FakeNotificationSink".

---

### Task 3: compute_next_interval — pure cadence math

The pr-comments poller cycles fast while there's activity, slow while quiet. Encode the math as a pure function — drift-proof, exhaustively testable.

- [ ] **Files**: `src/smith_acp/watchdog/pollers/cadence.py`, `tests/watchdog/pollers/test_cadence.py`

- [ ] **Source**:

```python
"""compute_next_interval — pure cadence math for the pr-comments poller.

While there's pending fixer activity (recent emit), poll at the fast
interval (60s). After N quiet cycles, scale up to the slow interval
(30min). A "kick" file forces an immediate cycle (sleep=0).

| activity              | quiet_cycles | next_interval_seconds |
|-----------------------|--------------|-----------------------|
| kick file present     | reset to 0   | 0  (immediate)        |
| just emitted          | reset to 0   | 60                    |
| quiet                 | 1..3         | 60                    |
| quiet                 | 4..9         | 300                   |
| quiet                 | 10+          | 1800                  |
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


_FAST_SECONDS = 60
_MEDIUM_SECONDS = 300
_SLOW_SECONDS = 1800
_FAST_QUIET_LIMIT = 3
_MEDIUM_QUIET_LIMIT = 9


class CadenceUpdate(BaseModel):
    """Result of one cadence decision."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    next_interval_seconds: int
    next_quiet_cycles: int


def compute_next_interval(
    *,
    kick_present: bool,
    just_emitted: bool,
    quiet_cycles: int,
) -> CadenceUpdate:
    """Pure function: produce the next interval + updated quiet counter."""
    if kick_present:
        return CadenceUpdate(next_interval_seconds=0, next_quiet_cycles=0)
    if just_emitted:
        return CadenceUpdate(next_interval_seconds=_FAST_SECONDS, next_quiet_cycles=0)

    new_quiet = quiet_cycles + 1
    if new_quiet <= _FAST_QUIET_LIMIT:
        seconds = _FAST_SECONDS
    elif new_quiet <= _MEDIUM_QUIET_LIMIT:
        seconds = _MEDIUM_SECONDS
    else:
        seconds = _SLOW_SECONDS
    return CadenceUpdate(next_interval_seconds=seconds, next_quiet_cycles=new_quiet)
```

- [ ] **Test**:

```python
"""Tests for compute_next_interval."""
from __future__ import annotations

from smith_acp.watchdog.pollers.cadence import compute_next_interval


class TestCadence:
    def test_kick_forces_immediate(self) -> None:
        r = compute_next_interval(kick_present=True, just_emitted=False, quiet_cycles=5)
        assert r.next_interval_seconds == 0
        assert r.next_quiet_cycles == 0

    def test_just_emitted_resets_to_fast(self) -> None:
        r = compute_next_interval(kick_present=False, just_emitted=True, quiet_cycles=20)
        assert r.next_interval_seconds == 60
        assert r.next_quiet_cycles == 0

    def test_first_quiet_cycle_stays_fast(self) -> None:
        r = compute_next_interval(kick_present=False, just_emitted=False, quiet_cycles=0)
        assert r.next_interval_seconds == 60
        assert r.next_quiet_cycles == 1

    def test_third_quiet_cycle_still_fast(self) -> None:
        r = compute_next_interval(kick_present=False, just_emitted=False, quiet_cycles=2)
        assert r.next_interval_seconds == 60
        assert r.next_quiet_cycles == 3

    def test_fourth_quiet_cycle_medium(self) -> None:
        r = compute_next_interval(kick_present=False, just_emitted=False, quiet_cycles=3)
        assert r.next_interval_seconds == 300
        assert r.next_quiet_cycles == 4

    def test_ninth_quiet_cycle_still_medium(self) -> None:
        r = compute_next_interval(kick_present=False, just_emitted=False, quiet_cycles=8)
        assert r.next_interval_seconds == 300
        assert r.next_quiet_cycles == 9

    def test_tenth_quiet_cycle_slow(self) -> None:
        r = compute_next_interval(kick_present=False, just_emitted=False, quiet_cycles=9)
        assert r.next_interval_seconds == 1800
        assert r.next_quiet_cycles == 10

    def test_kick_takes_priority_over_just_emitted(self) -> None:
        r = compute_next_interval(kick_present=True, just_emitted=True, quiet_cycles=5)
        assert r.next_interval_seconds == 0
        assert r.next_quiet_cycles == 0
```

- [ ] **Verify + commit** with subject "Phase 6 P6-T3: compute_next_interval — cadence math".

---

### Task 4: JiraCandidateFetcher Protocol + Fake

- [ ] **Files**: `src/smith_acp/watchdog/pollers/jira_candidate_fetcher.py`, `tests/watchdog/pollers/test_jira_candidate_fetcher.py`

- [ ] **Source**:

```python
"""JiraCandidateFetcher — abstraction over fetching JIRA candidates.

Production (Phase 6.x): wraps gh JIRA bridge or atlassian REST to query
tickets in `jira_eligible_status` for the project. Tests use FakeJiraCandidateFetcher.
"""
from __future__ import annotations

from typing import Protocol


class JiraCandidateFetcher(Protocol):
    async def fetch(self) -> list[str]: ...


class FakeJiraCandidateFetcher:
    """Test double. Pre-register sequences of candidate lists; pops one per call."""

    def __init__(self, script: list[list[str]] | None = None) -> None:
        self._script: list[list[str]] = list(script or [])
        self.fetch_count = 0

    def enqueue(self, candidates: list[str]) -> None:
        self._script.append(list(candidates))

    async def fetch(self) -> list[str]:
        self.fetch_count += 1
        if not self._script:
            return []
        return self._script.pop(0)
```

- [ ] **Test**:

```python
"""Tests for FakeJiraCandidateFetcher."""
from __future__ import annotations

import pytest

from smith_acp.watchdog.pollers.jira_candidate_fetcher import (
    FakeJiraCandidateFetcher,
    JiraCandidateFetcher,
)


class TestFakeJiraCandidateFetcher:
    @pytest.mark.asyncio
    async def test_default_empty(self) -> None:
        f = FakeJiraCandidateFetcher()
        assert await f.fetch() == []
        assert f.fetch_count == 1

    @pytest.mark.asyncio
    async def test_script_pops_in_order(self) -> None:
        f = FakeJiraCandidateFetcher(script=[["APP-1"], ["APP-1", "APP-2"]])
        assert await f.fetch() == ["APP-1"]
        assert await f.fetch() == ["APP-1", "APP-2"]
        assert await f.fetch() == []
        assert f.fetch_count == 3

    @pytest.mark.asyncio
    async def test_enqueue(self) -> None:
        f = FakeJiraCandidateFetcher()
        f.enqueue(["X-1"])
        assert await f.fetch() == ["X-1"]

    def test_protocol_check(self) -> None:
        f: JiraCandidateFetcher = FakeJiraCandidateFetcher()
        assert f is not None
```

- [ ] **Verify + commit** with subject "Phase 6 P6-T4: JiraCandidateFetcher Protocol + Fake".

---

### Task 5: PrCommentsFetcher Protocol + Fake + PrThreadsSnapshot

- [ ] **Files**: `src/smith_acp/watchdog/pollers/pr_comments_fetcher.py`, `tests/watchdog/pollers/test_pr_comments_fetcher.py`

- [ ] **Source**:

```python
"""PrCommentsFetcher — abstraction over fetching unresolved review threads.

Production (Phase 6.x): wraps `gh api graphql` for review thread queries.
Tests use FakePrCommentsFetcher.
"""
from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field


class PrThreadsSnapshot(BaseModel):
    """One snapshot of unresolved review threads on a PR."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    pr_number: int = Field(..., gt=0)
    branch: str = Field(..., min_length=1)
    unresolved_thread_ids: list[str] = Field(default_factory=lambda: [])


class PrCommentsFetcher(Protocol):
    async def fetch(self, *, pr_number: int) -> PrThreadsSnapshot: ...


class FakePrCommentsFetcher:
    """Test double. Pre-register snapshots per pr_number; pops one per call.

    If the script is exhausted for a pr_number, returns an empty snapshot
    (no unresolved threads).
    """

    def __init__(self) -> None:
        self._scripts: dict[int, list[PrThreadsSnapshot]] = {}
        self._default_branch: dict[int, str] = {}
        self.fetch_count = 0

    def enqueue(self, snapshot: PrThreadsSnapshot) -> None:
        self._scripts.setdefault(snapshot.pr_number, []).append(snapshot)
        self._default_branch.setdefault(snapshot.pr_number, snapshot.branch)

    async def fetch(self, *, pr_number: int) -> PrThreadsSnapshot:
        self.fetch_count += 1
        queue = self._scripts.get(pr_number)
        if queue:
            return queue.pop(0)
        branch = self._default_branch.get(pr_number, "main")
        return PrThreadsSnapshot(
            pr_number=pr_number,
            branch=branch,
            unresolved_thread_ids=[],
        )
```

- [ ] **Test**:

```python
"""Tests for FakePrCommentsFetcher."""
from __future__ import annotations

import pytest

from smith_acp.watchdog.pollers.pr_comments_fetcher import (
    FakePrCommentsFetcher,
    PrCommentsFetcher,
    PrThreadsSnapshot,
)


class TestFakePrCommentsFetcher:
    @pytest.mark.asyncio
    async def test_default_empty_snapshot(self) -> None:
        f = FakePrCommentsFetcher()
        snap = await f.fetch(pr_number=891)
        assert snap.pr_number == 891
        assert snap.unresolved_thread_ids == []

    @pytest.mark.asyncio
    async def test_enqueue_returns_in_order(self) -> None:
        f = FakePrCommentsFetcher()
        f.enqueue(PrThreadsSnapshot(
            pr_number=891, branch="task/x", unresolved_thread_ids=["A"],
        ))
        f.enqueue(PrThreadsSnapshot(
            pr_number=891, branch="task/x", unresolved_thread_ids=["A", "B"],
        ))
        s1 = await f.fetch(pr_number=891)
        s2 = await f.fetch(pr_number=891)
        s3 = await f.fetch(pr_number=891)
        assert s1.unresolved_thread_ids == ["A"]
        assert s2.unresolved_thread_ids == ["A", "B"]
        assert s3.unresolved_thread_ids == []
        assert s3.branch == "task/x"

    @pytest.mark.asyncio
    async def test_per_pr_isolation(self) -> None:
        f = FakePrCommentsFetcher()
        f.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b1", unresolved_thread_ids=["x"],
        ))
        f.enqueue(PrThreadsSnapshot(
            pr_number=2, branch="b2", unresolved_thread_ids=["y"],
        ))
        s1 = await f.fetch(pr_number=1)
        s2 = await f.fetch(pr_number=2)
        assert s1.unresolved_thread_ids == ["x"]
        assert s2.unresolved_thread_ids == ["y"]

    def test_protocol_check(self) -> None:
        p: PrCommentsFetcher = FakePrCommentsFetcher()
        assert p is not None
```

- [ ] **Verify + commit** with subject "Phase 6 P6-T5: PrCommentsFetcher Protocol + Fake".

---

### Task 6: StopFileWatcher Protocol + Fake

- [ ] **Files**: `src/smith_acp/watchdog/pollers/stop_file_watcher.py`, `tests/watchdog/pollers/test_stop_file_watcher.py`

- [ ] **Source**:

```python
"""StopFileWatcher — abstraction over checking the .smith/STOP marker.

Production (Phase 6.x): wraps `Path.exists()` on the configured stop path.
Tests use FakeStopFileWatcher which drives presence transitions.
"""
from __future__ import annotations

from typing import Protocol


class StopFileWatcher(Protocol):
    async def is_present(self) -> bool: ...


class FakeStopFileWatcher:
    """Test double. Toggle presence directly; pollers see what you set."""

    def __init__(self, present: bool = False) -> None:
        self._present = present
        self.check_count = 0

    def set_present(self, present: bool) -> None:
        self._present = present

    async def is_present(self) -> bool:
        self.check_count += 1
        return self._present
```

- [ ] **Test**:

```python
"""Tests for FakeStopFileWatcher."""
from __future__ import annotations

import pytest

from smith_acp.watchdog.pollers.stop_file_watcher import (
    FakeStopFileWatcher,
    StopFileWatcher,
)


class TestFakeStopFileWatcher:
    @pytest.mark.asyncio
    async def test_default_absent(self) -> None:
        w = FakeStopFileWatcher()
        assert await w.is_present() is False
        assert w.check_count == 1

    @pytest.mark.asyncio
    async def test_initial_present(self) -> None:
        w = FakeStopFileWatcher(present=True)
        assert await w.is_present() is True

    @pytest.mark.asyncio
    async def test_toggle(self) -> None:
        w = FakeStopFileWatcher(present=False)
        assert await w.is_present() is False
        w.set_present(True)
        assert await w.is_present() is True
        w.set_present(False)
        assert await w.is_present() is False

    def test_protocol_check(self) -> None:
        w: StopFileWatcher = FakeStopFileWatcher()
        assert w is not None
```

- [ ] **Verify + commit** with subject "Phase 6 P6-T6: StopFileWatcher Protocol + Fake".

---

### Task 7: JiraPoller

Periodically calls `JiraCandidateFetcher`, emits `jira.new_candidates` ONLY when the candidate set has changed (avoid noisy duplicate emits).

- [ ] **Files**: `src/smith_acp/watchdog/pollers/jira_poller.py`, `tests/watchdog/pollers/test_jira_poller.py`

- [ ] **Source**:

```python
"""JiraPoller — periodically scans for new JIRA candidates."""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from smith_acp.state.notification import Notification
from smith_acp.state.notification_payload import JiraNewCandidatesPayload
from smith_acp.watchdog.pollers.jira_candidate_fetcher import JiraCandidateFetcher
from smith_acp.watchdog.pollers.notification_sink import NotificationSink


class JiraPoller:
    """Run an async loop that emits jira.new_candidates when the set changes."""

    def __init__(
        self,
        *,
        fetcher: JiraCandidateFetcher,
        sink: NotificationSink,
        interval_seconds: int,
    ) -> None:
        self._fetcher = fetcher
        self._sink = sink
        self._interval = interval_seconds
        self._last_seen: frozenset[str] = frozenset()

    async def run_one_cycle(self) -> None:
        """One poll iteration; exposed for testability."""
        current = frozenset(await self._fetcher.fetch())
        if current == self._last_seen:
            return
        self._last_seen = current
        if not current:
            return  # transition to empty isn't worth emitting
        await self._sink.emit(Notification(
            received_at=datetime.now(UTC),
            payload=JiraNewCandidatesPayload(
                kind="jira.new_candidates",
                candidate_keys=sorted(current),
            ),
        ))

    async def run(self, *, stop_event: asyncio.Event) -> None:
        """Long-lived async task. Returns when stop_event is set."""
        while not stop_event.is_set():
            await self.run_one_cycle()
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=self._interval)
            except TimeoutError:
                continue
```

- [ ] **Test**:

```python
"""Tests for JiraPoller."""
from __future__ import annotations

import pytest

from smith_acp.state.notification_payload import JiraNewCandidatesPayload
from smith_acp.watchdog.pollers.jira_candidate_fetcher import FakeJiraCandidateFetcher
from smith_acp.watchdog.pollers.jira_poller import JiraPoller
from smith_acp.watchdog.pollers.notification_sink import FakeNotificationSink


class TestJiraPoller:
    @pytest.mark.asyncio
    async def test_emits_on_new_candidates(self) -> None:
        fetcher = FakeJiraCandidateFetcher(script=[["APP-1"]])
        sink = FakeNotificationSink()
        poller = JiraPoller(fetcher=fetcher, sink=sink, interval_seconds=60)

        await poller.run_one_cycle()
        assert len(sink.emitted) == 1
        payload = sink.emitted[0].payload
        assert isinstance(payload, JiraNewCandidatesPayload)
        assert payload.candidate_keys == ["APP-1"]

    @pytest.mark.asyncio
    async def test_no_emit_when_unchanged(self) -> None:
        fetcher = FakeJiraCandidateFetcher(script=[["APP-1"], ["APP-1"]])
        sink = FakeNotificationSink()
        poller = JiraPoller(fetcher=fetcher, sink=sink, interval_seconds=60)

        await poller.run_one_cycle()
        await poller.run_one_cycle()
        assert len(sink.emitted) == 1   # second cycle: same set, no emit

    @pytest.mark.asyncio
    async def test_emits_again_when_set_grows(self) -> None:
        fetcher = FakeJiraCandidateFetcher(script=[["APP-1"], ["APP-1", "APP-2"]])
        sink = FakeNotificationSink()
        poller = JiraPoller(fetcher=fetcher, sink=sink, interval_seconds=60)

        await poller.run_one_cycle()
        await poller.run_one_cycle()
        assert len(sink.emitted) == 2

    @pytest.mark.asyncio
    async def test_no_emit_on_empty(self) -> None:
        fetcher = FakeJiraCandidateFetcher(script=[[]])
        sink = FakeNotificationSink()
        poller = JiraPoller(fetcher=fetcher, sink=sink, interval_seconds=60)

        await poller.run_one_cycle()
        assert sink.emitted == []
```

- [ ] **Verify + commit** with subject "Phase 6 P6-T7: JiraPoller".

---

### Task 8: PrCommentsPoller

Polls one PR's review threads, emits `pr.new_comments` ONLY when the unresolved set grows (new threads appear). Uses `compute_next_interval` to adjust its sleep.

- [ ] **Files**: `src/smith_acp/watchdog/pollers/pr_comments_poller.py`, `tests/watchdog/pollers/test_pr_comments_poller.py`

- [ ] **Source**:

```python
"""PrCommentsPoller — per-PR poller for unresolved review threads.

Emits pr.new_comments when the set of unresolved thread_ids grows.
Cadence adjusts via compute_next_interval — fast (60s) when active,
slowing through 300s and 1800s as quiet cycles accumulate.
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from smith_acp.state.notification import Notification
from smith_acp.state.notification_payload import PrNewCommentsPayload
from smith_acp.watchdog.pollers.cadence import compute_next_interval
from smith_acp.watchdog.pollers.notification_sink import NotificationSink
from smith_acp.watchdog.pollers.pr_comments_fetcher import PrCommentsFetcher
from smith_acp.watchdog.pollers.stop_file_watcher import StopFileWatcher


class PrCommentsPoller:
    """One per PR. Polls for new unresolved threads."""

    def __init__(
        self,
        *,
        pr_number: int,
        fetcher: PrCommentsFetcher,
        sink: NotificationSink,
        kick_watcher: StopFileWatcher,
    ) -> None:
        self._pr_number = pr_number
        self._fetcher = fetcher
        self._sink = sink
        self._kick_watcher = kick_watcher
        self._known_thread_ids: frozenset[str] = frozenset()
        self._quiet_cycles = 0
        self._next_interval_seconds = 60

    @property
    def next_interval_seconds(self) -> int:
        """Current sleep target — for testability."""
        return self._next_interval_seconds

    async def run_one_cycle(self) -> bool:
        """One poll iteration. Returns True if a notification was emitted."""
        snapshot = await self._fetcher.fetch(pr_number=self._pr_number)
        current = frozenset(snapshot.unresolved_thread_ids)
        new_ids = current - self._known_thread_ids
        self._known_thread_ids = current

        emitted = False
        if new_ids:
            await self._sink.emit(Notification(
                received_at=datetime.now(UTC),
                payload=PrNewCommentsPayload(
                    kind="pr.new_comments",
                    pr_number=self._pr_number,
                    branch=snapshot.branch,
                    new_thread_ids=sorted(new_ids),
                ),
            ))
            emitted = True

        kick = await self._kick_watcher.is_present()
        update = compute_next_interval(
            kick_present=kick,
            just_emitted=emitted,
            quiet_cycles=self._quiet_cycles,
        )
        self._next_interval_seconds = update.next_interval_seconds
        self._quiet_cycles = update.next_quiet_cycles
        return emitted

    async def run(self, *, stop_event: asyncio.Event) -> None:
        """Long-lived loop. Returns when stop_event is set."""
        while not stop_event.is_set():
            await self.run_one_cycle()
            if self._next_interval_seconds == 0:
                continue
            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=self._next_interval_seconds,
                )
            except TimeoutError:
                continue
```

Note: `StopFileWatcher` here is overloaded to also be the kick-file watcher in production — both are simple "does this marker file exist?" abstractions. If the impl team prefers, the kick-watcher and stop-watcher can be separate Protocols, but they have identical shape, so reusing is fine.

- [ ] **Test**:

```python
"""Tests for PrCommentsPoller."""
from __future__ import annotations

import pytest

from smith_acp.state.notification_payload import PrNewCommentsPayload
from smith_acp.watchdog.pollers.notification_sink import FakeNotificationSink
from smith_acp.watchdog.pollers.pr_comments_fetcher import (
    FakePrCommentsFetcher,
    PrThreadsSnapshot,
)
from smith_acp.watchdog.pollers.pr_comments_poller import PrCommentsPoller
from smith_acp.watchdog.pollers.stop_file_watcher import FakeStopFileWatcher


def _make_poller(
    pr_number: int,
    fetcher: FakePrCommentsFetcher,
    sink: FakeNotificationSink,
    kick: FakeStopFileWatcher | None = None,
) -> PrCommentsPoller:
    return PrCommentsPoller(
        pr_number=pr_number,
        fetcher=fetcher,
        sink=sink,
        kick_watcher=kick or FakeStopFileWatcher(present=False),
    )


class TestPrCommentsPoller:
    @pytest.mark.asyncio
    async def test_emits_on_first_threads(self) -> None:
        fetcher = FakePrCommentsFetcher()
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=891, branch="task/x", unresolved_thread_ids=["A", "B"],
        ))
        sink = FakeNotificationSink()
        poller = _make_poller(891, fetcher, sink)

        emitted = await poller.run_one_cycle()
        assert emitted is True
        assert len(sink.emitted) == 1
        payload = sink.emitted[0].payload
        assert isinstance(payload, PrNewCommentsPayload)
        assert payload.pr_number == 891
        assert sorted(payload.new_thread_ids) == ["A", "B"]

    @pytest.mark.asyncio
    async def test_emits_only_diffs_on_grow(self) -> None:
        fetcher = FakePrCommentsFetcher()
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b", unresolved_thread_ids=["A"],
        ))
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b", unresolved_thread_ids=["A", "B"],
        ))
        sink = FakeNotificationSink()
        poller = _make_poller(1, fetcher, sink)

        await poller.run_one_cycle()
        await poller.run_one_cycle()
        assert len(sink.emitted) == 2
        payload2 = sink.emitted[1].payload
        assert isinstance(payload2, PrNewCommentsPayload)
        assert payload2.new_thread_ids == ["B"]   # only the new one

    @pytest.mark.asyncio
    async def test_no_emit_when_set_unchanged(self) -> None:
        fetcher = FakePrCommentsFetcher()
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b", unresolved_thread_ids=["A"],
        ))
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b", unresolved_thread_ids=["A"],
        ))
        sink = FakeNotificationSink()
        poller = _make_poller(1, fetcher, sink)

        await poller.run_one_cycle()
        await poller.run_one_cycle()
        assert len(sink.emitted) == 1

    @pytest.mark.asyncio
    async def test_no_emit_on_shrink(self) -> None:
        """Threads being resolved shouldn't trigger an emit."""
        fetcher = FakePrCommentsFetcher()
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b", unresolved_thread_ids=["A", "B"],
        ))
        fetcher.enqueue(PrThreadsSnapshot(
            pr_number=1, branch="b", unresolved_thread_ids=["A"],
        ))
        sink = FakeNotificationSink()
        poller = _make_poller(1, fetcher, sink)

        await poller.run_one_cycle()
        await poller.run_one_cycle()
        assert len(sink.emitted) == 1   # only the initial emit

    @pytest.mark.asyncio
    async def test_quiet_cycles_slow_cadence(self) -> None:
        fetcher = FakePrCommentsFetcher()
        sink = FakeNotificationSink()
        poller = _make_poller(1, fetcher, sink)

        # Four empty cycles → cadence should reach medium (300s)
        for _ in range(4):
            await poller.run_one_cycle()
        assert poller.next_interval_seconds == 300

    @pytest.mark.asyncio
    async def test_kick_forces_immediate(self) -> None:
        fetcher = FakePrCommentsFetcher()
        sink = FakeNotificationSink()
        kick = FakeStopFileWatcher(present=False)
        poller = _make_poller(1, fetcher, sink, kick)

        # accumulate quiet cycles
        for _ in range(5):
            await poller.run_one_cycle()
        assert poller.next_interval_seconds > 60

        # operator drops the kick file
        kick.set_present(True)
        await poller.run_one_cycle()
        assert poller.next_interval_seconds == 0
```

- [ ] **Verify + commit** with subject "Phase 6 P6-T8: PrCommentsPoller".

---

### Task 9: StopSentinelPoller

Watches the stop marker, emits `stop.requested` when it appears, `stop.lifted` when it disappears. Only emits on transitions.

- [ ] **Files**: `src/smith_acp/watchdog/pollers/stop_sentinel_poller.py`, `tests/watchdog/pollers/test_stop_sentinel_poller.py`

- [ ] **Source**:

```python
"""StopSentinelPoller — watches .smith/STOP marker, emits transitions."""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from smith_acp.state.notification import Notification
from smith_acp.state.notification_payload import (
    StopLiftedPayload,
    StopRequestedPayload,
)
from smith_acp.watchdog.pollers.notification_sink import NotificationSink
from smith_acp.watchdog.pollers.stop_file_watcher import StopFileWatcher


class StopSentinelPoller:
    """Watches the stop marker; emits stop.requested / stop.lifted on transitions."""

    def __init__(
        self,
        *,
        watcher: StopFileWatcher,
        sink: NotificationSink,
        interval_seconds: int = 2,
    ) -> None:
        self._watcher = watcher
        self._sink = sink
        self._interval = interval_seconds
        self._last_present: bool | None = None  # None = first cycle, no transition yet

    async def run_one_cycle(self) -> None:
        present = await self._watcher.is_present()
        if self._last_present is None:
            self._last_present = present
            # If the file is already present on startup, emit stop.requested
            # so the daemon enters stopped state.
            if present:
                await self._sink.emit(Notification(
                    received_at=datetime.now(UTC),
                    payload=StopRequestedPayload(kind="stop.requested"),
                ))
            return
        if present and not self._last_present:
            await self._sink.emit(Notification(
                received_at=datetime.now(UTC),
                payload=StopRequestedPayload(kind="stop.requested"),
            ))
        elif not present and self._last_present:
            await self._sink.emit(Notification(
                received_at=datetime.now(UTC),
                payload=StopLiftedPayload(kind="stop.lifted"),
            ))
        self._last_present = present

    async def run(self, *, stop_event: asyncio.Event) -> None:
        while not stop_event.is_set():
            await self.run_one_cycle()
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=self._interval)
            except TimeoutError:
                continue
```

- [ ] **Test**:

```python
"""Tests for StopSentinelPoller."""
from __future__ import annotations

import pytest

from smith_acp.state.notification_payload import (
    StopLiftedPayload,
    StopRequestedPayload,
)
from smith_acp.watchdog.pollers.notification_sink import FakeNotificationSink
from smith_acp.watchdog.pollers.stop_file_watcher import FakeStopFileWatcher
from smith_acp.watchdog.pollers.stop_sentinel_poller import StopSentinelPoller


class TestStopSentinelPoller:
    @pytest.mark.asyncio
    async def test_no_emit_when_initially_absent(self) -> None:
        watcher = FakeStopFileWatcher(present=False)
        sink = FakeNotificationSink()
        poller = StopSentinelPoller(watcher=watcher, sink=sink)
        await poller.run_one_cycle()
        assert sink.emitted == []

    @pytest.mark.asyncio
    async def test_initial_present_emits_stop_requested(self) -> None:
        watcher = FakeStopFileWatcher(present=True)
        sink = FakeNotificationSink()
        poller = StopSentinelPoller(watcher=watcher, sink=sink)
        await poller.run_one_cycle()
        assert len(sink.emitted) == 1
        assert isinstance(sink.emitted[0].payload, StopRequestedPayload)

    @pytest.mark.asyncio
    async def test_absent_to_present_emits_stop_requested(self) -> None:
        watcher = FakeStopFileWatcher(present=False)
        sink = FakeNotificationSink()
        poller = StopSentinelPoller(watcher=watcher, sink=sink)
        await poller.run_one_cycle()
        watcher.set_present(True)
        await poller.run_one_cycle()
        assert len(sink.emitted) == 1
        assert isinstance(sink.emitted[0].payload, StopRequestedPayload)

    @pytest.mark.asyncio
    async def test_present_to_absent_emits_stop_lifted(self) -> None:
        watcher = FakeStopFileWatcher(present=True)
        sink = FakeNotificationSink()
        poller = StopSentinelPoller(watcher=watcher, sink=sink)
        await poller.run_one_cycle()   # initial: stop.requested
        watcher.set_present(False)
        await poller.run_one_cycle()
        assert len(sink.emitted) == 2
        assert isinstance(sink.emitted[0].payload, StopRequestedPayload)
        assert isinstance(sink.emitted[1].payload, StopLiftedPayload)

    @pytest.mark.asyncio
    async def test_no_emit_on_steady_state(self) -> None:
        watcher = FakeStopFileWatcher(present=False)
        sink = FakeNotificationSink()
        poller = StopSentinelPoller(watcher=watcher, sink=sink)
        for _ in range(5):
            await poller.run_one_cycle()
        assert sink.emitted == []
```

- [ ] **Verify + commit** with subject "Phase 6 P6-T9: StopSentinelPoller".

---

### Task 10: Re-export from pollers package + integration smoke test

- [ ] Modify `src/smith_acp/watchdog/pollers/__init__.py` to re-export the three poller classes + their input Protocols + Fake doubles + `NotificationSink` / `FakeNotificationSink`.
- [ ] Add `tests/watchdog/pollers/test_pollers_integration.py` smoke test that constructs all three pollers, drives one cycle each against a shared `FakeNotificationSink`, and asserts they emit independently.
- [ ] Commit with subject "Phase 6 P6-T10: re-export + integration smoke test".

---

## Self-review

**Spec coverage**: Phase 6 from the spec is "pollers (~1 day) — run as async tasks in the daemon, emit typed notifications." Tasks 1–9 cover the three poller classes plus their Protocol-injected dependencies; Task 10 wires re-exports.

**No external services**: every external surface (gh, JIRA, filesystem) is Protocol-injected. Tests use only Fake variants. No real subprocess, no real gh, no real JIRA, no real filesystem polling.

**Type discipline**: pydantic v2 for every data type (`PrThreadsSnapshot`, `CadenceUpdate`, the four `NotificationPayload` variants); Protocol for every dependency; Literal-typed discriminator `kind`; pyright strict throughout.

**Drift-proofing**: cadence math is a pure function (no LLM, no prompt). Each poller's transition-emit logic is explicit code, not "the LLM remembers to compare sets."

**Migration note**: P6-T1 changes `Notification.payload` from `dict[str, Any]` to a typed union. Verify no existing call sites construct Notifications with raw dict payloads before submitting that change.
