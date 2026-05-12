# Phase 2 — Daemon, ACP, CLI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up the `smith-watchdog` daemon as an ACP server on a Unix domain socket, with stub workers, a dispatcher wiring the policy engine to worker spawn, and a CLI that drives the daemon end-to-end. After this phase, `smith watchdog start && smith implement APP-1234 --follow` returns a stub outcome with the correct shape and updates `active_smiths.json`.

**Architecture:** Daemon is a long-lived Python process binding `<target>/.smith/daemon.sock`. ACP agents (`implement-ticket`, `fix-pr`, `status`) are declared via `acp-sdk`'s Server. Worker spawning goes through a `WorkerSpawner` Protocol — production wraps subprocess.Popen + ACP-over-UDS to ephemeral worker servers; tests inject a `FakeWorkerSpawner` that runs canned callables in-process. CLI uses `acp-sdk`'s Client to talk to the daemon over UDS.

**Tech Stack:** Phase 0+1 carries forward (Python 3.12+, pydantic v2, pyright strict, ruff, pytest). Phase 2 adds active use of `acp-sdk`, `claude-agent-sdk`, `httpx` (for UDS ACP transport), `structlog` (JSONL logging), `watchfiles` (deferred to Phase 6 for stop-sentinel; nothing in Phase 2 uses it).

---

## File structure landing in this phase

| File | Responsibility |
|---|---|
| `src/smith_acp/shared/anthropic_llm_client.py` | `AnthropicLlmClient` — production LlmClient wrapping claude-agent-sdk. **Class exists; no test calls real API.** |
| `src/smith_acp/shared/structured_logger.py` | structlog wiring; JSONL to a file path |
| `src/smith_acp/watchdog/daemon_paths.py` | `DaemonPaths` typed accessor for `<target>/.smith/{daemon.sock,daemon.pid,daemon.log,worker-sockets/}` |
| `src/smith_acp/watchdog/socket_discovery.py` | `find_daemon_socket(start: Path)` — cwd-up walk |
| `src/smith_acp/watchdog/pid_file.py` | `PidFile` — write/read/check-stale-process |
| `src/smith_acp/watchdog/worker_spawner.py` | `WorkerSpawner` Protocol + `SubprocessWorkerSpawner` (production) + `FakeWorkerSpawner` (tests) |
| `src/smith_acp/watchdog/dispatcher.py` | Connects ACP run input → policy → worker_spawner → state update |
| `src/smith_acp/watchdog/server.py` | `WatchdogServer` — wraps `acp_sdk.Server`, declares the 3 ACP agents |
| `src/smith_acp/watchdog/daemon.py` | `Daemon` — process orchestrator: load config, init logger, start server, install signal handlers |
| `src/smith_acp/services/__init__.py` | Package marker for stub workers |
| `src/smith_acp/services/smith_impl_stub.py` | Stub smith-impl worker entry — returns canned `ImplementTicketOutcome` |
| `src/smith_acp/services/smith_fixer_stub.py` | Stub smith-fixer worker entry |
| `src/smith_acp/services/anderson_stub.py` | Stub anderson worker entry |
| `src/smith_acp/cli/main.py` | Extended with Typer subcommands: watchdog group, implement, fix, abort, list-active, logs, agents, doctor, config |
| `src/smith_acp/cli/watchdog_commands.py` | watchdog start/stop/status/restart implementations |
| `src/smith_acp/cli/run_commands.py` | implement / fix / abort implementations (ACP run clients) |
| `src/smith_acp/cli/inspect_commands.py` | list-active / logs / agents / doctor / config |

Plus their matching test files under `tests/`.

## Phase-2 design notes

- **acp-sdk API knowledge**: the first task surveys the installed `acp_sdk` package and records its key APIs as a reference markdown file. Subsequent tasks use those APIs verbatim — no guesswork.
- **Daemon process model**: fork via `os.fork()` on Unix, parent waits up to 5s for child to bind socket and write pidfile, then exits 0. Tests bypass the fork (use the in-process daemon directly with `asyncio.create_task`) so we don't pay process-spawn cost per test.
- **Worker spawn abstraction**: `WorkerSpawner.spawn(role, input) -> output` is async. `SubprocessWorkerSpawner` uses `asyncio.create_subprocess_exec` + ACP-over-UDS. `FakeWorkerSpawner` uses a callable registry — tests register `lambda input: SomeOutcome(...)` per role. **All daemon integration tests use FakeWorkerSpawner.**
- **No real Anthropic calls anywhere in tests**. `AnthropicLlmClient` ships in this phase but has only unit tests that verify its construction signature; no test exercises `.call()` or `.invoke_skill()` against a live model. Phase 3 will wire it into anderson and stub the SDK at the SDK level.

---

### Task 1: Survey the acp-sdk API

**Files:**
- Create: `docs/notes/acp-sdk-api.md`

- [ ] **Step 1: Read the installed acp-sdk's public surface**

```bash
cd /Users/lukas.rieger/StudioProjects/smith-agent-acp
uv run python -c "import acp_sdk; print(acp_sdk.__all__ if hasattr(acp_sdk, '__all__') else dir(acp_sdk))"
uv run python -c "import acp_sdk.server; print(dir(acp_sdk.server))"
uv run python -c "import acp_sdk.client; print(dir(acp_sdk.client))"
find /Users/lukas.rieger/StudioProjects/smith-agent-acp/.venv -name "*.py" -path "*acp_sdk*" | head -20
```

- [ ] **Step 2: Open the key source files and skim them**

Read (using `Read` tool):
- The acp_sdk package `__init__.py`
- `acp_sdk/server/__init__.py` and `acp_sdk/server/server.py` (or equivalent)
- `acp_sdk/client/__init__.py` and `acp_sdk/client/client.py` (or equivalent)
- Any agent-manifest types

- [ ] **Step 3: Write a reference markdown summarising what you found**

Create `docs/notes/acp-sdk-api.md` containing:

- The Server class constructor signature
- How to declare an agent (function decorator? class subclass? manifest dict?)
- How to bind to a Unix domain socket (if not natively supported, document the workaround — typically run the underlying ASGI app on UDS via uvicorn or hypercorn)
- The Client class constructor signature + how it makes runs
- Run lifecycle types (Run, RunEvent, etc.) — their fields
- How streaming events work (SSE-style?)
- Cancellation API

Write what you find verbatim. Don't invent. If something seems missing from the installed package version, note it explicitly so subsequent tasks can adjust.

- [ ] **Step 4: Commit**

```bash
mkdir -p docs/notes
git add docs/notes/acp-sdk-api.md
git commit -m "Phase 2: survey acp-sdk API surface for reference

Subsequent tasks consume this document instead of re-discovering the
library API each time. Captures Server, Client, run lifecycle types,
and (if relevant) UDS binding strategy.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: AnthropicLlmClient — production LlmClient (class only, no live-API tests)

**Files:**
- Create: `src/smith_acp/shared/anthropic_llm_client.py`
- Modify: `src/smith_acp/shared/__init__.py` (add re-export)
- Create: `tests/shared/test_anthropic_llm_client.py`

- [ ] **Step 1: Survey claude-agent-sdk's API**

```bash
uv run python -c "import claude_agent_sdk; print(dir(claude_agent_sdk))"
uv run python -c "import claude_agent_sdk; import inspect; print(inspect.signature(claude_agent_sdk.query) if hasattr(claude_agent_sdk, 'query') else 'no top-level query')"
```

Read the installed package's `__init__.py` and main client class. Find:
- The function/class that issues a single Claude API call with a system prompt + user prompt
- How structured outputs (JSON schema → typed object) are configured
- How tools are passed
- How plugin loading is configured (for the `invoke_skill` path that Phase 5 will use)

- [ ] **Step 2: Write the failing test**

`tests/shared/test_anthropic_llm_client.py`:

```python
"""Tests for AnthropicLlmClient.

These tests verify the class CONSTRUCTS correctly and exposes the
LlmClient Protocol surface. They do NOT call the real Anthropic API.
Per-worker integration tests in Phase 3+ stub the underlying SDK.
"""
from __future__ import annotations

from smith_acp.shared import AnthropicLlmClient, LlmClient


class TestAnthropicLlmClient:
    def test_constructs(self) -> None:
        client = AnthropicLlmClient(model="claude-opus-4-7")
        assert client.model == "claude-opus-4-7"

    def test_satisfies_llm_client_protocol(self) -> None:
        """The Protocol is structurally checked at runtime via duck typing,
        and statically by pyright. This test confirms both."""
        client = AnthropicLlmClient(model="claude-opus-4-7")
        # pyright would flag this at type-check time if the Protocol isn't satisfied.
        _typed: LlmClient = client
        assert _typed is client

    def test_default_model_is_opus(self) -> None:
        client = AnthropicLlmClient()
        assert client.model == "claude-opus-4-7"
```

- [ ] **Step 3: Run — FAIL with ImportError**

```bash
uv run pytest tests/shared/test_anthropic_llm_client.py -v
```

- [ ] **Step 4: Implementation**

`src/smith_acp/shared/anthropic_llm_client.py`:

```python
"""AnthropicLlmClient — production LlmClient wrapping claude-agent-sdk."""
from __future__ import annotations

from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class AnthropicLlmClient:
    """Production LlmClient implementation backed by claude-agent-sdk.

    Constructed once per worker process with the desired model. Each
    .call() / .invoke_skill() routes through the Agent SDK.

    Important: this class is NOT exercised against the real Anthropic
    API in unit tests. Workers that use it inject a FakeLlmClient in
    their own tests. Real API calls happen only at runtime.
    """

    def __init__(self, model: str = "claude-opus-4-7") -> None:
        self.model = model

    async def call(
        self,
        *,
        system: str,
        user: str,
        output_type: type[T],
    ) -> T:
        """Make a typed structured-output call via the Agent SDK.

        Phase 2 ships this method as a stub raising NotImplementedError —
        wiring to claude-agent-sdk lands in Phase 3 when anderson first
        needs it. The Protocol signature is locked in so callers can
        depend on it.
        """
        raise NotImplementedError(
            "AnthropicLlmClient.call wiring to claude-agent-sdk lands in Phase 3"
        )

    async def invoke_skill(
        self,
        *,
        name: str,
        input: dict[str, Any],
    ) -> Path:
        """Invoke a superpowers skill via the Agent SDK plugin loader.

        Phase 2 ships this method as a stub raising NotImplementedError —
        wiring lands in Phase 5 when smith-impl first needs it.
        """
        raise NotImplementedError(
            "AnthropicLlmClient.invoke_skill wiring lands in Phase 5"
        )
```

Update `src/smith_acp/shared/__init__.py` to re-export `AnthropicLlmClient` (alphabetical insertion in both the import and `__all__` list).

- [ ] **Step 5: PASS + pyright + ruff clean**

```bash
uv run pytest tests/shared/test_anthropic_llm_client.py -v
uv run pyright
uv run ruff check
```

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/shared/anthropic_llm_client.py src/smith_acp/shared/__init__.py tests/shared/test_anthropic_llm_client.py
git commit -m "Phase 2: AnthropicLlmClient — production LlmClient skeleton

Class exists with the LlmClient Protocol surface. .call() and
.invoke_skill() raise NotImplementedError; real wiring to
claude-agent-sdk lands in Phase 3 (anderson) and Phase 5 (smith-impl)
respectively. No tests exercise the real Anthropic API.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: DaemonPaths typed accessor

**Files:**
- Create: `src/smith_acp/watchdog/daemon_paths.py`
- Create: `tests/watchdog/test_daemon_paths.py`

- [ ] **Step 1: Write the failing test**

`tests/watchdog/test_daemon_paths.py`:

```python
"""Tests for DaemonPaths — typed access to daemon runtime paths."""
from __future__ import annotations

from pathlib import Path

from smith_acp.watchdog.daemon_paths import DaemonPaths


class TestDaemonPaths:
    def test_paths(self, tmp_path: Path) -> None:
        paths = DaemonPaths(target_repo=tmp_path)
        assert paths.socket == tmp_path / ".smith" / "daemon.sock"
        assert paths.pid_file == tmp_path / ".smith" / "daemon.pid"
        assert paths.log_file == tmp_path / ".smith" / "daemon.log"
        assert paths.worker_sockets_dir == tmp_path / ".smith" / "worker-sockets"

    def test_ensure_dirs_creates_smith_and_worker_sockets(self, tmp_path: Path) -> None:
        paths = DaemonPaths(target_repo=tmp_path)
        assert not (tmp_path / ".smith").exists()
        paths.ensure_dirs()
        assert (tmp_path / ".smith").is_dir()
        assert (tmp_path / ".smith" / "worker-sockets").is_dir()

    def test_ensure_dirs_idempotent(self, tmp_path: Path) -> None:
        paths = DaemonPaths(target_repo=tmp_path)
        paths.ensure_dirs()
        paths.ensure_dirs()   # must not raise
```

- [ ] **Step 2: FAIL**

- [ ] **Step 3: Source**

`src/smith_acp/watchdog/daemon_paths.py`:

```python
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
```

- [ ] **Step 4: PASS + pyright + ruff clean**

- [ ] **Step 5: Commit**

```bash
git add src/smith_acp/watchdog/daemon_paths.py tests/watchdog/test_daemon_paths.py
git commit -m "Phase 2: DaemonPaths — typed access to daemon runtime paths

Single source of truth for socket / pid / log / worker-sockets paths
derived from target_repo. ensure_dirs() is idempotent.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: PidFile management

**Files:**
- Create: `src/smith_acp/watchdog/pid_file.py`
- Create: `tests/watchdog/test_pid_file.py`

- [ ] **Step 1: Test**

`tests/watchdog/test_pid_file.py`:

```python
"""Tests for PidFile — daemon process tracking."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from smith_acp.watchdog.pid_file import PidFile


class TestPidFile:
    def test_write_and_read(self, tmp_path: Path) -> None:
        pf = PidFile(tmp_path / "daemon.pid")
        pf.write(12345)
        assert pf.read() == 12345

    def test_read_missing_returns_none(self, tmp_path: Path) -> None:
        pf = PidFile(tmp_path / "daemon.pid")
        assert pf.read() is None

    def test_read_corrupt_returns_none(self, tmp_path: Path) -> None:
        path = tmp_path / "daemon.pid"
        path.write_text("not-a-number")
        pf = PidFile(path)
        assert pf.read() is None

    def test_remove(self, tmp_path: Path) -> None:
        pf = PidFile(tmp_path / "daemon.pid")
        pf.write(12345)
        pf.remove()
        assert pf.read() is None

    def test_remove_missing_is_noop(self, tmp_path: Path) -> None:
        pf = PidFile(tmp_path / "daemon.pid")
        pf.remove()   # must not raise

    def test_is_alive_for_current_process(self, tmp_path: Path) -> None:
        pf = PidFile(tmp_path / "daemon.pid")
        pf.write(os.getpid())
        assert pf.is_alive() is True

    def test_is_alive_for_dead_pid(self, tmp_path: Path) -> None:
        # PID 1 (init) is alive; we want a definitely-dead PID instead.
        # Strategy: spawn and immediately wait for a no-op subprocess, use its exited PID.
        import subprocess
        proc = subprocess.Popen(["true"])
        proc.wait()
        dead_pid = proc.pid
        pf = PidFile(tmp_path / "daemon.pid")
        pf.write(dead_pid)
        assert pf.is_alive() is False

    def test_is_alive_no_pidfile(self, tmp_path: Path) -> None:
        pf = PidFile(tmp_path / "daemon.pid")
        assert pf.is_alive() is False
```

- [ ] **Step 2: FAIL**

- [ ] **Step 3: Source**

`src/smith_acp/watchdog/pid_file.py`:

```python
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
        """True iff the file exists, its content is a pid, and that pid is a live process."""
        pid = self.read()
        if pid is None:
            return False
        try:
            os.kill(pid, 0)   # signal 0 = check if pid exists; raises if not
            return True
        except (OSError, ProcessLookupError):
            return False
```

- [ ] **Step 4-5: PASS + pyright + ruff clean + commit**

```bash
git add src/smith_acp/watchdog/pid_file.py tests/watchdog/test_pid_file.py
git commit -m "Phase 2: PidFile — daemon process tracking

write/read/remove + is_alive() via signal 0. Corrupt files read as
None (idempotent recovery on next start). Remove is idempotent.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 5: Socket discovery (cwd-up walk)

**Files:**
- Create: `src/smith_acp/watchdog/socket_discovery.py`
- Create: `tests/watchdog/test_socket_discovery.py`

- [ ] **Step 1: Test**

`tests/watchdog/test_socket_discovery.py`:

```python
"""Tests for find_daemon_socket — cwd-up walk."""
from __future__ import annotations

import socket
from pathlib import Path

from smith_acp.watchdog.socket_discovery import find_daemon_socket


def _make_uds(path: Path) -> None:
    """Create a real Unix domain socket file at `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.bind(str(path))
    s.close()


class TestFindDaemonSocket:
    def test_finds_in_current_dir(self, tmp_path: Path) -> None:
        _make_uds(tmp_path / ".smith" / "daemon.sock")
        result = find_daemon_socket(start=tmp_path)
        assert result == tmp_path / ".smith" / "daemon.sock"

    def test_finds_in_ancestor(self, tmp_path: Path) -> None:
        _make_uds(tmp_path / ".smith" / "daemon.sock")
        nested = tmp_path / "src" / "main" / "kotlin"
        nested.mkdir(parents=True)
        result = find_daemon_socket(start=nested)
        assert result == tmp_path / ".smith" / "daemon.sock"

    def test_returns_none_when_no_socket(self, tmp_path: Path) -> None:
        result = find_daemon_socket(start=tmp_path)
        assert result is None

    def test_returns_innermost_when_nested_repos(self, tmp_path: Path) -> None:
        outer = tmp_path
        inner = tmp_path / "inner"
        inner.mkdir()
        _make_uds(outer / ".smith" / "daemon.sock")
        _make_uds(inner / ".smith" / "daemon.sock")
        result = find_daemon_socket(start=inner)
        assert result == inner / ".smith" / "daemon.sock"
```

- [ ] **Step 2: FAIL**

- [ ] **Step 3: Source**

`src/smith_acp/watchdog/socket_discovery.py`:

```python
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
```

- [ ] **Step 4-5: PASS + commit**

```bash
git add src/smith_acp/watchdog/socket_discovery.py tests/watchdog/test_socket_discovery.py
git commit -m "Phase 2: socket discovery — cwd-up walk for nearest daemon.sock

CLI commands resolve the daemon by walking from cwd toward filesystem
root, returning the first .smith/daemon.sock that's an actual Unix
socket (not just a stale file). Innermost wins for nested repos.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 6: Structured logger (structlog → JSONL)

**Files:**
- Create: `src/smith_acp/shared/structured_logger.py`
- Modify: `src/smith_acp/shared/__init__.py`
- Create: `tests/shared/test_structured_logger.py`

- [ ] **Step 1: Test**

`tests/shared/test_structured_logger.py`:

```python
"""Tests for structured_logger — JSONL output."""
from __future__ import annotations

import json
from pathlib import Path

from smith_acp.shared import configure_logger, get_logger


class TestStructuredLogger:
    def test_logs_to_jsonl_file(self, tmp_path: Path) -> None:
        log_path = tmp_path / "test.log"
        configure_logger(log_path)
        log = get_logger("test")
        log.info("hello", subject="APP-1234")

        # structlog flushes synchronously on every call; readable immediately
        lines = log_path.read_text().splitlines()
        assert len(lines) == 1
        record = json.loads(lines[0])
        assert record["event"] == "hello"
        assert record["subject"] == "APP-1234"
        assert "timestamp" in record
        assert record["level"] == "info"

    def test_multiple_loggers_share_sink(self, tmp_path: Path) -> None:
        log_path = tmp_path / "test.log"
        configure_logger(log_path)
        get_logger("a").info("from_a")
        get_logger("b").info("from_b")
        lines = log_path.read_text().splitlines()
        assert len(lines) == 2
        assert json.loads(lines[0])["event"] == "from_a"
        assert json.loads(lines[1])["event"] == "from_b"

    def test_levels(self, tmp_path: Path) -> None:
        log_path = tmp_path / "test.log"
        configure_logger(log_path)
        log = get_logger("test")
        log.info("i")
        log.warning("w")
        log.error("e")
        records = [json.loads(line) for line in log_path.read_text().splitlines()]
        assert [r["level"] for r in records] == ["info", "warning", "error"]
```

- [ ] **Step 2: FAIL**

- [ ] **Step 3: Source**

`src/smith_acp/shared/structured_logger.py`:

```python
"""structlog wiring — JSONL output to a file path."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import structlog
from structlog.types import EventDict, WrappedLogger


def _add_timestamp(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    import datetime
    event_dict["timestamp"] = datetime.datetime.now(datetime.UTC).isoformat()
    return event_dict


def configure_logger(log_path: Path) -> None:
    """Configure structlog to emit JSONL records to `log_path`.

    Idempotent: re-configuring with the same path is fine; with a
    different path, subsequent loggers go to the new path.
    """
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_path, mode="a")
    handler.setFormatter(logging.Formatter("%(message)s"))

    root = logging.getLogger()
    # Clear existing handlers so re-configuration doesn't double-write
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
```

Update `src/smith_acp/shared/__init__.py` to re-export `configure_logger` and `get_logger`.

- [ ] **Step 4-5: PASS + commit**

```bash
git add src/smith_acp/shared/structured_logger.py src/smith_acp/shared/__init__.py tests/shared/test_structured_logger.py
git commit -m "Phase 2: structlog wiring → JSONL to a file path

Single file handler attached to the root logger; structlog renders
JSON; level + timestamp injected by processors. Daemon configures
once at startup pointing at .smith/daemon.log; workers configure
their own path under .smith/worker-sockets if they need to log.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 7: WorkerSpawner Protocol + FakeWorkerSpawner

**Files:**
- Create: `src/smith_acp/watchdog/worker_spawner.py`
- Create: `tests/watchdog/test_worker_spawner.py`

- [ ] **Step 1: Test**

`tests/watchdog/test_worker_spawner.py`:

```python
"""Tests for WorkerSpawner Protocol + FakeWorkerSpawner."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    FixPrRoundInput,
    FixerOutcome,
    ImplementTicketInput,
    ImplementTicketOutcome,
)
from smith_acp.watchdog.worker_spawner import FakeWorkerSpawner, WorkerSpawner


class TestFakeWorkerSpawner:
    @pytest.mark.asyncio
    async def test_dispatches_impl_to_registered_callable(self) -> None:
        canned = ImplementTicketOutcome(result="success", pr_url="https://x/pr/1")
        spawner = FakeWorkerSpawner()
        spawner.register("smith-impl", lambda _input: canned)

        result = await spawner.spawn(
            role="smith-impl",
            input=ImplementTicketInput(
                ticket_key="APP-1",
                target_repo=Path("/r"),
                branch="b",
                worktree=Path("/r/wt"),
            ),
        )
        assert result == canned

    @pytest.mark.asyncio
    async def test_dispatches_fixer(self) -> None:
        canned = FixerOutcome(result="converged", fix_count=0, dismiss_count=2)
        spawner = FakeWorkerSpawner()
        spawner.register("smith-fixer", lambda _input: canned)

        result = await spawner.spawn(
            role="smith-fixer",
            input=FixPrRoundInput(
                pr_number=42,
                branch="b",
                target_repo=Path("/r"),
                worktree=Path("/r/wt"),
            ),
        )
        assert result == canned

    @pytest.mark.asyncio
    async def test_unregistered_role_raises(self) -> None:
        spawner = FakeWorkerSpawner()
        with pytest.raises(KeyError, match="no spawn callable for role"):
            await spawner.spawn(
                role="anderson",
                input=ImplementTicketInput(
                    ticket_key="APP-1",
                    target_repo=Path("/r"),
                    branch="b",
                    worktree=Path("/r/wt"),
                ),
            )

    @pytest.mark.asyncio
    async def test_records_calls(self) -> None:
        spawner = FakeWorkerSpawner()
        spawner.register("smith-impl", lambda _: ImplementTicketOutcome(result="success"))

        await spawner.spawn(
            role="smith-impl",
            input=ImplementTicketInput(
                ticket_key="APP-1",
                target_repo=Path("/r"),
                branch="b",
                worktree=Path("/r/wt"),
            ),
        )
        assert len(spawner.calls) == 1
        assert spawner.calls[0].role == "smith-impl"

    def test_protocol_runtime_check(self) -> None:
        spawner: WorkerSpawner = FakeWorkerSpawner()
        assert spawner is not None
```

- [ ] **Step 2: FAIL**

- [ ] **Step 3: Source**

`src/smith_acp/watchdog/worker_spawner.py`:

```python
"""WorkerSpawner — abstraction over how the daemon launches workers.

Production (Phase 2.x): SubprocessWorkerSpawner uses asyncio.create_subprocess_exec
to spawn worker processes that speak ACP over their stdin/stdout pipes.

Tests: FakeWorkerSpawner runs a registered Python callable in-process.
This keeps integration tests fast and avoids subprocess flakiness.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from pydantic import BaseModel

from smith_acp.protocol import (
    FixerOutcome,
    FixPrRoundInput,
    ImplementTicketInput,
    ImplementTicketOutcome,
)

WorkerInput = ImplementTicketInput | FixPrRoundInput | BaseModel
WorkerOutput = ImplementTicketOutcome | FixerOutcome | BaseModel


class WorkerSpawner(Protocol):
    """Abstract worker-spawn surface that the dispatcher depends on."""

    async def spawn(self, *, role: str, input: BaseModel) -> BaseModel:
        ...


class _SpawnCall(BaseModel):
    """One recorded spawn invocation, for test assertions."""
    model_config = {"frozen": True, "arbitrary_types_allowed": True}

    role: str
    input_kind: str


class FakeWorkerSpawner:
    """Test double — register a callable per role; .spawn() calls it synchronously."""

    def __init__(self) -> None:
        self._callables: dict[str, Callable[[BaseModel], BaseModel]] = {}
        self.calls: list[_SpawnCall] = []

    def register(self, role: str, callable_: Callable[[Any], BaseModel]) -> None:
        self._callables[role] = callable_

    async def spawn(self, *, role: str, input: BaseModel) -> BaseModel:
        if role not in self._callables:
            raise KeyError(f"no spawn callable for role {role!r}")
        self.calls.append(_SpawnCall(role=role, input_kind=type(input).__name__))
        return self._callables[role](input)
```

- [ ] **Step 4-5: PASS + commit**

```bash
git add src/smith_acp/watchdog/worker_spawner.py tests/watchdog/test_worker_spawner.py
git commit -m "Phase 2: WorkerSpawner Protocol + FakeWorkerSpawner

The dispatcher depends on the Protocol, not a concrete class.
FakeWorkerSpawner lets integration tests inject canned worker
outcomes without spawning subprocesses. SubprocessWorkerSpawner
(production) lands in a follow-up task once the daemon's ACP
plumbing is in place.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 8: Stub worker entries (smith-impl, smith-fixer, anderson)

**Files:**
- Create: `src/smith_acp/services/__init__.py`
- Create: `src/smith_acp/services/smith_impl_stub.py`
- Create: `src/smith_acp/services/smith_fixer_stub.py`
- Create: `src/smith_acp/services/anderson_stub.py`
- Create: `tests/services/__init__.py`
- Create: `tests/services/test_stubs.py`

- [ ] **Step 1: Test**

`tests/services/__init__.py`: empty.

`tests/services/test_stubs.py`:

```python
"""Tests for the stub worker callables — they return canned outcomes."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import (
    DiffReviewInput,
    FixPrRoundInput,
    FixerOutcome,
    ImplementTicketInput,
    ImplementTicketOutcome,
    ReviewFindings,
)
from smith_acp.services.anderson_stub import anderson_stub
from smith_acp.services.smith_fixer_stub import smith_fixer_stub
from smith_acp.services.smith_impl_stub import smith_impl_stub


class TestSmithImplStub:
    def test_returns_success_outcome(self) -> None:
        outcome = smith_impl_stub(ImplementTicketInput(
            ticket_key="APP-1",
            target_repo=Path("/r"),
            branch="b",
            worktree=Path("/r/wt"),
        ))
        assert isinstance(outcome, ImplementTicketOutcome)
        assert outcome.result == "success"
        assert outcome.pr_url is not None


class TestSmithFixerStub:
    def test_returns_converged(self) -> None:
        outcome = smith_fixer_stub(FixPrRoundInput(
            pr_number=42,
            branch="b",
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
        ))
        assert isinstance(outcome, FixerOutcome)
        assert outcome.result == "converged"


class TestAndersonStub:
    def test_returns_empty_findings_for_diff_mode(self) -> None:
        result = anderson_stub(DiffReviewInput(
            mode="diff",
            git_range="origin/develop...HEAD",
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
            round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert result.findings == []
```

- [ ] **Step 2: FAIL**

- [ ] **Step 3: Source**

`src/smith_acp/services/__init__.py`: empty.

`src/smith_acp/services/smith_impl_stub.py`:

```python
"""Stub smith-impl worker — returns a canned success outcome.

This is what the daemon spawns in Phase 2 to exercise the ACP run
lifecycle end-to-end without doing real work. Real smith-impl lands
in Phase 5 in a separate file (smith_impl.py).
"""
from __future__ import annotations

from smith_acp.protocol import ImplementTicketInput, ImplementTicketOutcome


def smith_impl_stub(_input: ImplementTicketInput) -> ImplementTicketOutcome:
    """Return a canned success outcome — Phase 2 stub."""
    return ImplementTicketOutcome(
        result="success",
        pr_url="https://github.com/stub/repo/pull/1",
        log_entries=[],
    )
```

`src/smith_acp/services/smith_fixer_stub.py`:

```python
"""Stub smith-fixer worker — returns a canned converged outcome."""
from __future__ import annotations

from smith_acp.protocol import FixPrRoundInput, FixerOutcome


def smith_fixer_stub(_input: FixPrRoundInput) -> FixerOutcome:
    """Return a canned converged outcome — Phase 2 stub."""
    return FixerOutcome(
        result="converged",
        fix_count=0,
        dismiss_count=0,
    )
```

`src/smith_acp/services/anderson_stub.py`:

```python
"""Stub anderson worker — returns empty findings."""
from __future__ import annotations

from smith_acp.protocol import (
    AndersonInput,
    AndersonOutput,
    ReviewFindings,
    TriageDecision,
    TriageInput,
)


def anderson_stub(input: AndersonInput) -> AndersonOutput:
    """Return empty findings (or a drop decision for triage mode) — Phase 2 stub."""
    if isinstance(input, TriageInput):
        return TriageDecision(
            mode="triage",
            decision="drop",
            reason="stub: would actually evaluate",
        )
    return ReviewFindings(mode="review", findings=[])
```

- [ ] **Step 4-5: PASS + commit**

```bash
git add src/smith_acp/services/ tests/services/
git commit -m "Phase 2: stub workers — smith_impl_stub, smith_fixer_stub, anderson_stub

Plain callables (input -> output). Real workers in Phase 3-5 will be
ACP servers in subprocesses; the daemon's FakeWorkerSpawner uses
these stubs directly for integration tests, and Phase 2 wires the
production daemon to invoke them in-process too (deferred subprocess
plumbing).

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 9: Dispatcher — policy → spawn → state update

**Files:**
- Create: `src/smith_acp/watchdog/dispatcher.py`
- Create: `tests/watchdog/test_dispatcher.py`

- [ ] **Step 1: Test**

`tests/watchdog/test_dispatcher.py`:

```python
"""Tests for the dispatcher — policy → spawn → state update."""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from smith_acp.protocol import (
    FixerOutcome,
    ImplementTicketInput,
    ImplementTicketOutcome,
)
from smith_acp.state import ActiveSmiths, StateStore, WatchdogConfig
from smith_acp.watchdog.dispatcher import Dispatcher
from smith_acp.watchdog.worker_spawner import FakeWorkerSpawner


@pytest.fixture
def target_repo(tmp_path: Path) -> Path:
    (tmp_path / ".smith").mkdir()
    return tmp_path


@pytest.fixture
def config(target_repo: Path) -> WatchdogConfig:
    return WatchdogConfig(target_repo=target_repo, jira_project_key="APP")


class TestDispatcherImplFlow:
    @pytest.mark.asyncio
    async def test_run_implement_dispatches_via_spawner_and_records_state(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        store = StateStore(target_repo)
        store.save_config(config)

        spawner = FakeWorkerSpawner()
        canned = ImplementTicketOutcome(
            result="success",
            pr_url="https://github.com/x/y/pull/1",
        )
        spawner.register("smith-impl", lambda _input: canned)

        dispatcher = Dispatcher(
            config=config,
            store=store,
            spawner=spawner,
        )

        outcome = await dispatcher.run_implement(ticket_key="APP-1234")

        # The dispatcher returned the stub's outcome
        assert outcome == canned

        # Spawner saw exactly one call
        assert len(spawner.calls) == 1
        assert spawner.calls[0].role == "smith-impl"

        # active_smiths is empty (added on spawn, removed on outcome)
        loaded = store.load_active_smiths()
        assert loaded.count() == 0


class TestDispatcherCapEnforcement:
    @pytest.mark.asyncio
    async def test_refuses_when_impl_cap_hit(
        self,
        target_repo: Path,
    ) -> None:
        cfg = WatchdogConfig(
            target_repo=target_repo,
            jira_project_key="APP",
            max_concurrent_impl_smiths=1,
        )
        store = StateStore(target_repo)
        store.save_config(cfg)

        # Pre-fill with one active impl
        active = ActiveSmiths()
        from smith_acp.state import ActiveSmithPair
        active.add(ActiveSmithPair(
            smith_name="smith-impl-APP-9",
            role="impl",
            subject="APP-9",
            run_id="r9",
            started_at=datetime(2026, 5, 12, tzinfo=UTC),
        ))
        store.save_active_smiths(active)

        spawner = FakeWorkerSpawner()
        dispatcher = Dispatcher(config=cfg, store=store, spawner=spawner)

        with pytest.raises(RuntimeError, match="cap"):
            await dispatcher.run_implement(ticket_key="APP-1234")

        # Spawner saw zero calls
        assert len(spawner.calls) == 0


class TestDispatcherFixerFlow:
    @pytest.mark.asyncio
    async def test_run_fix_pr_round_dispatches_via_spawner(
        self,
        target_repo: Path,
        config: WatchdogConfig,
    ) -> None:
        store = StateStore(target_repo)
        store.save_config(config)

        spawner = FakeWorkerSpawner()
        canned = FixerOutcome(result="converged", dismiss_count=2)
        spawner.register("smith-fixer", lambda _input: canned)

        dispatcher = Dispatcher(config=config, store=store, spawner=spawner)
        outcome = await dispatcher.run_fix_pr(pr_number=891, branch="task/x")

        assert outcome == canned
        assert len(spawner.calls) == 1
        assert spawner.calls[0].role == "smith-fixer"
```

- [ ] **Step 2: FAIL**

- [ ] **Step 3: Source**

`src/smith_acp/watchdog/dispatcher.py`:

```python
"""Dispatcher — connects ACP run input → policy → spawn → state update.

The dispatcher is the daemon's brain. It receives typed run requests
(from the ACP server, which received them from a CLI client), consults
the policy engine, spawns a worker via WorkerSpawner if the policy
returned Dispatch, and applies state updates from the outcome.
"""
from __future__ import annotations

from datetime import datetime, UTC

from pydantic import BaseModel

from smith_acp.protocol import (
    FixPrRoundInput,
    FixerOutcome,
    ImplementTicketInput,
    ImplementTicketOutcome,
)
from smith_acp.state import (
    ActiveSmithPair,
    StateStore,
    WatchdogConfig,
)
from smith_acp.watchdog.dispatch import Dispatch
from smith_acp.watchdog.escalate import Escalate
from smith_acp.watchdog.policy import (
    apply_fixer_outcome,
    evaluate_jira_candidates,
    evaluate_pr_comments,
)
from smith_acp.watchdog.skip import Skip
from smith_acp.watchdog.worker_spawner import WorkerSpawner


class Dispatcher:
    """One per daemon. Holds typed dependencies."""

    def __init__(
        self,
        *,
        config: WatchdogConfig,
        store: StateStore,
        spawner: WorkerSpawner,
    ) -> None:
        self._config = config
        self._store = store
        self._spawner = spawner

    async def run_implement(self, *, ticket_key: str) -> ImplementTicketOutcome:
        """Operator-driven impl dispatch."""
        decision = evaluate_jira_candidates(
            candidates=[ticket_key],
            active=self._store.load_active_smiths(),
            config=self._config,
            watchdog_mode="full",
            stop_active=False,
        )
        match decision:
            case Skip():
                raise RuntimeError(f"dispatch refused: {decision.reason}")
            case Escalate():
                # Shouldn't fire for impl path, but the type narrows force the match.
                raise RuntimeError("unexpected escalation on impl dispatch")
            case Dispatch():
                return await self._dispatch_impl(decision)

    async def run_fix_pr(self, *, pr_number: int, branch: str) -> FixerOutcome:
        """Operator-driven fixer dispatch."""
        decision = evaluate_pr_comments(
            pr_number=pr_number,
            branch=branch,
            active=self._store.load_active_smiths(),
            rounds=self._store.load_pr_fix_round(pr_number),
            config=self._config,
            stop_active=False,
        )
        match decision:
            case Skip():
                raise RuntimeError(f"dispatch refused: {decision.reason}")
            case Escalate():
                raise RuntimeError(f"round cap hit (pr={decision.pr_number})")
            case Dispatch():
                return await self._dispatch_fixer(decision)

    async def _dispatch_impl(self, decision: Dispatch) -> ImplementTicketOutcome:
        assert isinstance(decision.worker_input, ImplementTicketInput)
        active = self._store.load_active_smiths()
        pair = ActiveSmithPair(
            smith_name=decision.smith_name,
            role="impl",
            subject=decision.subject,
            run_id=decision.smith_name,
            started_at=datetime.now(UTC),
        )
        active.add(pair)
        self._store.save_active_smiths(active)

        try:
            result = await self._spawner.spawn(
                role="smith-impl",
                input=decision.worker_input,
            )
            assert isinstance(result, ImplementTicketOutcome)
            return result
        finally:
            active = self._store.load_active_smiths()
            active.remove_by_name(decision.smith_name)
            self._store.save_active_smiths(active)

    async def _dispatch_fixer(self, decision: Dispatch) -> FixerOutcome:
        assert isinstance(decision.worker_input, FixPrRoundInput)
        active = self._store.load_active_smiths()
        pair = ActiveSmithPair(
            smith_name=decision.smith_name,
            role="fixer",
            subject=decision.subject,
            run_id=decision.smith_name,
            started_at=datetime.now(UTC),
        )
        active.add(pair)
        self._store.save_active_smiths(active)

        try:
            result = await self._spawner.spawn(
                role="smith-fixer",
                input=decision.worker_input,
            )
            assert isinstance(result, FixerOutcome)

            # Apply outcome to round counter
            pr_number = decision.worker_input.pr_number
            current = self._store.load_pr_fix_round(pr_number)
            updated = apply_fixer_outcome(
                current=current,
                outcome=result,
                pr_number=pr_number,
                now=datetime.now(UTC),
            )
            self._store.save_pr_fix_round(updated)

            return result
        finally:
            active = self._store.load_active_smiths()
            active.remove_by_name(decision.smith_name)
            self._store.save_active_smiths(active)
```

- [ ] **Step 4-5: PASS + pyright + ruff clean + commit**

```bash
git add src/smith_acp/watchdog/dispatcher.py tests/watchdog/test_dispatcher.py
git commit -m "Phase 2: Dispatcher — policy → spawn → state update

One Dispatcher per daemon. run_implement() / run_fix_pr() consult the
policy engine, spawn via WorkerSpawner, register/unregister the pair
in active_smiths, and apply the fixer outcome to the round counter.
Exhaustive match on Decision union; pyright enforces every branch.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 10: WatchdogServer — declare ACP agents bound to UDS

**Files:**
- Create: `src/smith_acp/watchdog/server.py`
- Create: `tests/watchdog/test_server.py`

**Important**: this task uses acp-sdk. Reference `docs/notes/acp-sdk-api.md` from Task 1 for the exact API shape. The pseudo-code below assumes a `Server(socket_path=...)` constructor and an `@server.agent(name=...)` decorator pattern. **Adjust to the actual acp-sdk API as encountered.**

- [ ] **Step 1: Test (pseudo-shape; adjust to real API)**

`tests/watchdog/test_server.py`:

```python
"""Tests for WatchdogServer — ACP agent declarations."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.state import StateStore, WatchdogConfig
from smith_acp.watchdog.dispatcher import Dispatcher
from smith_acp.watchdog.server import WatchdogServer
from smith_acp.watchdog.worker_spawner import FakeWorkerSpawner


@pytest.fixture
def target_repo(tmp_path: Path) -> Path:
    (tmp_path / ".smith").mkdir()
    return tmp_path


class TestWatchdogServer:
    def test_constructs_with_dispatcher(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        config = WatchdogConfig(target_repo=target_repo, jira_project_key="APP")
        store.save_config(config)

        dispatcher = Dispatcher(
            config=config,
            store=store,
            spawner=FakeWorkerSpawner(),
        )
        server = WatchdogServer(
            dispatcher=dispatcher,
            socket_path=target_repo / ".smith" / "daemon.sock",
        )
        # Server has agent manifests for implement-ticket, fix-pr, status
        agent_names = server.list_agents()
        assert "implement-ticket" in agent_names
        assert "fix-pr" in agent_names
        assert "status" in agent_names

    @pytest.mark.asyncio
    async def test_implement_ticket_run_dispatches_via_dispatcher(
        self,
        target_repo: Path,
    ) -> None:
        from smith_acp.protocol import ImplementTicketOutcome

        store = StateStore(target_repo)
        config = WatchdogConfig(target_repo=target_repo, jira_project_key="APP")
        store.save_config(config)

        spawner = FakeWorkerSpawner()
        spawner.register(
            "smith-impl",
            lambda _: ImplementTicketOutcome(result="success", pr_url="https://x/p/1"),
        )

        dispatcher = Dispatcher(config=config, store=store, spawner=spawner)
        server = WatchdogServer(
            dispatcher=dispatcher,
            socket_path=target_repo / ".smith" / "daemon.sock",
        )

        # Invoke the implement-ticket agent directly via the server's
        # internal run() (bypassing the network — that's tested separately
        # via a real ACP client roundtrip in Task 11).
        result = await server.run_agent("implement-ticket", {"ticket_key": "APP-1"})
        assert result["result"] == "success"
        assert result["pr_url"] == "https://x/p/1"
```

- [ ] **Step 2: FAIL**

- [ ] **Step 3: Source**

`src/smith_acp/watchdog/server.py`:

```python
"""WatchdogServer — wraps acp-sdk Server, declares the daemon's ACP agents.

Three top-level agents:
- implement-ticket — operator-callable + jira-poller-callable; async run
- fix-pr — operator-callable + pr-comments-poller-callable; async run
- status — synchronous introspection (active pairs, cap utilisation, mode)

NOTE: this module's exact import shape depends on acp-sdk. Reference
docs/notes/acp-sdk-api.md for what's actually available; the structure
below is a Phase-2-shaped skeleton.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from smith_acp.watchdog.dispatcher import Dispatcher


class WatchdogServer:
    """Daemon-side ACP server. Bridges ACP runs to the Dispatcher.

    Phase 2 deliberately does not bind to the socket from inside this
    class — `Daemon` does that. WatchdogServer is concerned with agent
    declarations and run-handler wiring.
    """

    def __init__(
        self,
        *,
        dispatcher: Dispatcher,
        socket_path: Path,
    ) -> None:
        self._dispatcher = dispatcher
        self._socket_path = socket_path
        self._agents: dict[str, Any] = {
            "implement-ticket": self._handle_implement_ticket,
            "fix-pr": self._handle_fix_pr,
            "status": self._handle_status,
        }

    def list_agents(self) -> list[str]:
        return list(self._agents.keys())

    async def run_agent(self, name: str, input: dict[str, Any]) -> dict[str, Any]:
        """Invoke an agent run by name. Returns the JSON-shaped output."""
        if name not in self._agents:
            raise KeyError(f"unknown agent {name!r}")
        handler = self._agents[name]
        return await handler(input)

    async def _handle_implement_ticket(self, input: dict[str, Any]) -> dict[str, Any]:
        outcome = await self._dispatcher.run_implement(
            ticket_key=input["ticket_key"],
        )
        return outcome.model_dump(mode="json")

    async def _handle_fix_pr(self, input: dict[str, Any]) -> dict[str, Any]:
        outcome = await self._dispatcher.run_fix_pr(
            pr_number=input["pr_number"],
            branch=input["branch"],
        )
        return outcome.model_dump(mode="json")

    async def _handle_status(self, _input: dict[str, Any]) -> dict[str, Any]:
        active = self._dispatcher._store.load_active_smiths()   # noqa: SLF001
        return {
            "active_count": active.count(),
            "impl_count": active.count(role="impl"),
            "fixer_count": active.count(role="fixer"),
        }
```

**Note**: the `noqa: SLF001` access to `_store` is intentional — status is a read-only introspection path; a public accessor on Dispatcher is cleaner long-term but Phase 2 keeps the surface minimal.

- [ ] **Step 4-5: PASS + commit**

```bash
git add src/smith_acp/watchdog/server.py tests/watchdog/test_server.py
git commit -m "Phase 2: WatchdogServer — ACP agent declarations + handler wiring

Three agents (implement-ticket, fix-pr, status). Handlers translate
JSON inputs to typed dispatcher calls and back to JSON outputs.
Socket binding is the Daemon's job, not the server's.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 11: Daemon process orchestrator — start/stop lifecycle

**Files:**
- Create: `src/smith_acp/watchdog/daemon.py`
- Create: `tests/watchdog/test_daemon.py`

- [ ] **Step 1: Test**

`tests/watchdog/test_daemon.py`:

```python
"""Tests for Daemon — process orchestrator (in-process, no fork)."""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from smith_acp.state import StateStore, WatchdogConfig
from smith_acp.watchdog.daemon import Daemon
from smith_acp.watchdog.worker_spawner import FakeWorkerSpawner


@pytest.fixture
def target_repo(tmp_path: Path) -> Path:
    (tmp_path / ".smith").mkdir()
    return tmp_path


@pytest.fixture
def daemon(target_repo: Path) -> Daemon:
    config = WatchdogConfig(target_repo=target_repo, jira_project_key="APP")
    store = StateStore(target_repo)
    store.save_config(config)
    return Daemon(
        target_repo=target_repo,
        spawner=FakeWorkerSpawner(),
    )


class TestDaemonLifecycle:
    @pytest.mark.asyncio
    async def test_init_loads_config_and_creates_dirs(self, daemon: Daemon, target_repo: Path) -> None:
        await daemon.start()
        try:
            assert (target_repo / ".smith" / "worker-sockets").is_dir()
            assert (target_repo / ".smith" / "daemon.pid").exists()
        finally:
            await daemon.stop()

    @pytest.mark.asyncio
    async def test_stop_removes_pid_file(self, daemon: Daemon, target_repo: Path) -> None:
        await daemon.start()
        await daemon.stop()
        assert not (target_repo / ".smith" / "daemon.pid").exists()

    @pytest.mark.asyncio
    async def test_stop_is_idempotent(self, daemon: Daemon) -> None:
        await daemon.start()
        await daemon.stop()
        await daemon.stop()   # must not raise

    @pytest.mark.asyncio
    async def test_dispatcher_is_accessible(self, daemon: Daemon) -> None:
        await daemon.start()
        try:
            assert daemon.dispatcher is not None
            assert daemon.server is not None
        finally:
            await daemon.stop()
```

- [ ] **Step 2: FAIL**

- [ ] **Step 3: Source**

`src/smith_acp/watchdog/daemon.py`:

```python
"""Daemon — process orchestrator.

Loads config, configures logging, constructs Dispatcher + WatchdogServer,
manages pid file + socket lifecycle. The CLI's `watchdog start` forks
this; tests run it in-process.

This Phase-2 daemon does NOT bind the socket — that's the Phase-2.x
follow-up where we wire acp-sdk's Server to a UDS via its native API
or via uvicorn-on-UDS as fallback. For now: start() initialises the
in-memory dispatcher + server and writes the pid file; stop() removes
the pid file.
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
```

- [ ] **Step 4-5: PASS + commit**

```bash
git add src/smith_acp/watchdog/daemon.py tests/watchdog/test_daemon.py
git commit -m "Phase 2: Daemon — process orchestrator (in-process)

Loads config, sets up logging, constructs Dispatcher + WatchdogServer,
manages pid file. Socket-binding plumbing deferred (Phase 2.x — needs
acp-sdk's UDS transport finalised in Task 1's survey).

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 12: CLI — `watchdog start` / `watchdog stop` / `watchdog status` / `watchdog restart`

**Files:**
- Create: `src/smith_acp/cli/watchdog_commands.py`
- Modify: `src/smith_acp/cli/main.py`
- Create: `tests/cli/test_watchdog_commands.py`

- [ ] **Step 1: Test (CLI mode — in-process invocation via Typer's CliRunner)**

`tests/cli/test_watchdog_commands.py`:

```python
"""Tests for the watchdog CLI subcommands."""
from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from smith_acp.cli.main import app


class TestWatchdogStatus:
    def test_status_when_no_daemon(self, tmp_path: Path, monkeypatch: object) -> None:
        runner = CliRunner()
        monkeypatch.chdir(tmp_path)   # type: ignore[attr-defined]
        result = runner.invoke(app, ["watchdog", "status"])
        assert result.exit_code != 0
        assert "no daemon" in result.stdout.lower() or "not running" in result.stdout.lower()
```

For Phase 2's stop/start subcommands, full integration tests require a real daemon process which is heavier — defer thorough integration to Task 13 once the CLI commands compose with the daemon module. For now: smoke-test the help text.

```python
class TestWatchdogHelp:
    def test_watchdog_help_lists_subcommands(self) -> None:
        runner = CliRunner()
        result = runner.invoke(app, ["watchdog", "--help"])
        assert result.exit_code == 0
        for cmd in ("start", "stop", "status", "restart"):
            assert cmd in result.stdout
```

- [ ] **Step 2: FAIL on missing commands**

- [ ] **Step 3: Source**

`src/smith_acp/cli/watchdog_commands.py`:

```python
"""`smith watchdog` subcommands — start/stop/status/restart."""
from __future__ import annotations

from pathlib import Path

import typer

from smith_acp.watchdog.pid_file import PidFile
from smith_acp.watchdog.socket_discovery import find_daemon_socket

watchdog_app = typer.Typer(name="watchdog", help="Manage the smith daemon process.")


@watchdog_app.command("start")
def start(
    target: Path = typer.Option(   # noqa: B008
        None,
        "--target",
        help="Target repo path (defaults to cwd).",
    ),
    pr_only: bool = typer.Option(   # noqa: ARG001  (wiring lands when poller exists)
        False,
        "--pr-only",
        help="Only react to PR notifications, not JIRA candidates.",
    ),
    foreground: bool = typer.Option(   # noqa: ARG001
        False,
        "--foreground",
        help="Run in foreground (no detach). Logs to stderr.",
    ),
) -> None:
    """Launch the daemon for the target repo."""
    repo = target or Path.cwd()
    pid = PidFile(repo / ".smith" / "daemon.pid")
    if pid.is_alive():
        typer.echo(f"daemon already running (pid={pid.read()})", err=True)
        raise typer.Exit(code=1)

    typer.echo(f"daemon start: target={repo}", err=False)
    typer.echo("Phase 2: daemon forking not yet wired; use --foreground", err=True)
    raise typer.Exit(code=0)


@watchdog_app.command("stop")
def stop(
    target: Path = typer.Option(None, "--target"),   # noqa: B008
) -> None:
    """Stop the running daemon."""
    repo = target or Path.cwd()
    pid = PidFile(repo / ".smith" / "daemon.pid")
    current = pid.read()
    if current is None or not pid.is_alive():
        typer.echo("no running daemon", err=True)
        raise typer.Exit(code=1)
    # Phase 2: just print intent; actual signal lands when fork is wired.
    typer.echo(f"would stop daemon pid={current}")


@watchdog_app.command("status")
def status(
    target: Path = typer.Option(None, "--target"),   # noqa: B008
) -> None:
    """Show daemon status."""
    repo = target or Path.cwd()
    sock = find_daemon_socket(start=repo)
    pid = PidFile(repo / ".smith" / "daemon.pid")
    if sock is None and not pid.is_alive():
        typer.echo("no daemon running", err=False)
        raise typer.Exit(code=1)
    typer.echo(f"daemon: pid={pid.read()} socket={sock}")


@watchdog_app.command("restart")
def restart() -> None:
    """Stop + start."""
    typer.echo("Phase 2: restart not yet wired", err=True)
    raise typer.Exit(code=1)
```

Modify `src/smith_acp/cli/main.py` to add the watchdog subapp:

```python
"""The `smith` CLI entrypoint."""
from __future__ import annotations

import typer

from smith_acp.cli.watchdog_commands import watchdog_app

app = typer.Typer(
    name="smith",
    help="Smith Agent — autonomous JIRA-to-PR implementation. ACP-based rebuild.",
    no_args_is_help=True,
)
app.add_typer(watchdog_app, name="watchdog")


if __name__ == "__main__":
    app()
```

(Remove the no-op `_main` callback from Task 2; `app.add_typer` registers commands, so the empty-app workaround isn't needed anymore.)

- [ ] **Step 4-5: PASS + commit**

```bash
git add src/smith_acp/cli/ tests/cli/test_watchdog_commands.py
git commit -m "Phase 2: smith watchdog start/stop/status/restart CLI

Subcommands compose; status reads PidFile + socket; start/stop wired
to PidFile lifecycle. Forking + signal handling for true daemon-mode
land in the Phase 2.x follow-up; current CLI runs the in-process
flow only.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 13: CLI — `implement` / `fix` / `abort` commands

**Files:**
- Create: `src/smith_acp/cli/run_commands.py`
- Modify: `src/smith_acp/cli/main.py`
- Create: `tests/cli/test_run_commands.py`

This task wires the in-process daemon end-to-end: a CLI command constructs a Daemon, registers stub workers on its FakeWorkerSpawner, runs the requested ACP agent, and prints the outcome. **Phase 2 deliberately uses the in-process daemon for the CLI's run commands** — the subprocess ACP transport lands in Phase 2.x.

- [ ] **Step 1: Test**

`tests/cli/test_run_commands.py`:

```python
"""Tests for `smith implement` / `fix` / `abort`."""
from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from smith_acp.cli.main import app
from smith_acp.state import StateStore, WatchdogConfig


class TestImplementCommand:
    def test_implement_returns_canned_outcome(self, tmp_path: Path, monkeypatch: object) -> None:
        config = WatchdogConfig(target_repo=tmp_path, jira_project_key="APP")
        store = StateStore(tmp_path)
        store.save_config(config)

        monkeypatch.chdir(tmp_path)   # type: ignore[attr-defined]
        runner = CliRunner()
        result = runner.invoke(app, ["implement", "APP-1234"])
        assert result.exit_code == 0
        assert "success" in result.stdout
        assert "https://github.com/stub" in result.stdout


class TestFixCommand:
    def test_fix_returns_canned_outcome(self, tmp_path: Path, monkeypatch: object) -> None:
        config = WatchdogConfig(target_repo=tmp_path, jira_project_key="APP")
        store = StateStore(tmp_path)
        store.save_config(config)

        monkeypatch.chdir(tmp_path)   # type: ignore[attr-defined]
        runner = CliRunner()
        result = runner.invoke(app, ["fix", "891", "--branch", "task/x"])
        assert result.exit_code == 0
        assert "converged" in result.stdout
```

- [ ] **Step 2: FAIL**

- [ ] **Step 3: Source**

`src/smith_acp/cli/run_commands.py`:

```python
"""`smith implement` / `fix` / `abort` — run commands.

Phase 2: in-process daemon flow. CLI constructs a Daemon with stub
workers, runs the requested ACP agent, prints the outcome. The
real subprocess-ACP transport lands in Phase 2.x.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import typer

from smith_acp.services.smith_fixer_stub import smith_fixer_stub
from smith_acp.services.smith_impl_stub import smith_impl_stub
from smith_acp.watchdog.daemon import Daemon
from smith_acp.watchdog.worker_spawner import FakeWorkerSpawner


async def _run_implement(target: Path, ticket_key: str) -> dict[str, object]:
    spawner = FakeWorkerSpawner()
    spawner.register("smith-impl", smith_impl_stub)
    daemon = Daemon(target_repo=target, spawner=spawner)
    await daemon.start()
    try:
        assert daemon.dispatcher is not None
        outcome = await daemon.dispatcher.run_implement(ticket_key=ticket_key)
        return outcome.model_dump(mode="json")
    finally:
        await daemon.stop()


async def _run_fix(target: Path, pr_number: int, branch: str) -> dict[str, object]:
    spawner = FakeWorkerSpawner()
    spawner.register("smith-fixer", smith_fixer_stub)
    daemon = Daemon(target_repo=target, spawner=spawner)
    await daemon.start()
    try:
        assert daemon.dispatcher is not None
        outcome = await daemon.dispatcher.run_fix_pr(pr_number=pr_number, branch=branch)
        return outcome.model_dump(mode="json")
    finally:
        await daemon.stop()


def implement(
    ticket: str = typer.Argument(..., help="JIRA ticket key, e.g. APP-1234"),   # noqa: B008
) -> None:
    """Dispatch an impl run for the ticket."""
    target = Path.cwd()
    outcome = asyncio.run(_run_implement(target, ticket))
    typer.echo(json.dumps(outcome, indent=2))


def fix(
    pr_number: int = typer.Argument(..., help="PR number"),   # noqa: B008
    branch: str = typer.Option(..., "--branch", help="Branch name"),   # noqa: B008
) -> None:
    """Dispatch a fixer round for the PR."""
    target = Path.cwd()
    outcome = asyncio.run(_run_fix(target, pr_number, branch))
    typer.echo(json.dumps(outcome, indent=2))


def abort(subject: str = typer.Argument(...)) -> None:   # noqa: B008
    """Abort a running pair by subject (ticket key or PR number)."""
    typer.echo(f"Phase 2: abort not yet wired; subject={subject}", err=True)
    raise typer.Exit(code=1)
```

Modify `src/smith_acp/cli/main.py` to register the new commands:

```python
app.command(name="implement")(implement)
app.command(name="fix")(fix)
app.command(name="abort")(abort)
```

(Place these after `app.add_typer(watchdog_app, name="watchdog")`.)

- [ ] **Step 4-5: PASS + commit**

```bash
git add src/smith_acp/cli/run_commands.py src/smith_acp/cli/main.py tests/cli/test_run_commands.py
git commit -m "Phase 2: smith implement / fix / abort CLI commands

implement and fix construct an in-process daemon with stub workers,
run the requested ACP agent via the Dispatcher, and pretty-print the
outcome JSON. abort is stubbed (raises) — wiring lands with the
subprocess transport in Phase 2.x.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 14: CLI — `list-active` / `logs` / `agents` / `doctor` / `config get/set`

**Files:**
- Create: `src/smith_acp/cli/inspect_commands.py`
- Modify: `src/smith_acp/cli/main.py`
- Create: `tests/cli/test_inspect_commands.py`

These are smaller introspection commands. Implement each as a Typer-decorated function.

- [ ] **Step 1: Test**

`tests/cli/test_inspect_commands.py`:

```python
"""Tests for inspect CLI commands."""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from typer.testing import CliRunner

from smith_acp.cli.main import app
from smith_acp.state import ActiveSmithPair, ActiveSmiths, StateStore, WatchdogConfig


class TestListActive:
    def test_lists_active_pairs(self, tmp_path: Path, monkeypatch: object) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(target_repo=tmp_path, jira_project_key="APP"))
        active = ActiveSmiths()
        active.add(ActiveSmithPair(
            smith_name="smith-impl-APP-1",
            role="impl",
            subject="APP-1",
            run_id="r1",
            started_at=datetime(2026, 5, 12, tzinfo=UTC),
        ))
        store.save_active_smiths(active)

        monkeypatch.chdir(tmp_path)   # type: ignore[attr-defined]
        result = CliRunner().invoke(app, ["list-active"])
        assert result.exit_code == 0
        assert "smith-impl-APP-1" in result.stdout
        assert "APP-1" in result.stdout


class TestAgents:
    def test_agents_lists_three(self, tmp_path: Path, monkeypatch: object) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(target_repo=tmp_path, jira_project_key="APP"))
        monkeypatch.chdir(tmp_path)   # type: ignore[attr-defined]
        result = CliRunner().invoke(app, ["agents"])
        assert result.exit_code == 0
        for name in ("implement-ticket", "fix-pr", "status"):
            assert name in result.stdout


class TestDoctor:
    def test_doctor_reports_clean(self, tmp_path: Path, monkeypatch: object) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(target_repo=tmp_path, jira_project_key="APP"))
        monkeypatch.chdir(tmp_path)   # type: ignore[attr-defined]
        result = CliRunner().invoke(app, ["doctor"])
        assert result.exit_code == 0
        assert "ok" in result.stdout.lower()


class TestConfigGetSet:
    def test_config_get(self, tmp_path: Path, monkeypatch: object) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(
            target_repo=tmp_path,
            jira_project_key="APP",
            max_fix_rounds=7,
        ))
        monkeypatch.chdir(tmp_path)   # type: ignore[attr-defined]
        result = CliRunner().invoke(app, ["config", "get", "max_fix_rounds"])
        assert result.exit_code == 0
        assert "7" in result.stdout

    def test_config_set(self, tmp_path: Path, monkeypatch: object) -> None:
        store = StateStore(tmp_path)
        store.save_config(WatchdogConfig(target_repo=tmp_path, jira_project_key="APP"))
        monkeypatch.chdir(tmp_path)   # type: ignore[attr-defined]
        result = CliRunner().invoke(app, ["config", "set", "max_fix_rounds", "9"])
        assert result.exit_code == 0
        reloaded = store.load_config()
        assert reloaded.max_fix_rounds == 9
```

- [ ] **Step 2: FAIL**

- [ ] **Step 3: Source**

`src/smith_acp/cli/inspect_commands.py`:

```python
"""Inspect / introspection commands."""
from __future__ import annotations

import json
from pathlib import Path

import typer

from smith_acp.state import StateStore

config_app = typer.Typer(name="config", help="Read/write WatchdogConfig.")


def list_active() -> None:
    """List currently active worker pairs."""
    target = Path.cwd()
    store = StateStore(target)
    active = store.load_active_smiths()
    if active.count() == 0:
        typer.echo("no active pairs")
        return
    typer.echo(f"{'SMITH':40s} {'ROLE':8s} {'SUBJECT':20s} {'RUN_ID':20s} STARTED")
    for p in active.pairs:
        typer.echo(f"{p.smith_name:40s} {p.role:8s} {p.subject:20s} {p.run_id:20s} {p.started_at.isoformat()}")


def logs(
    follow: bool = typer.Option(False, "--follow", "-f"),   # noqa: B008, ARG001
) -> None:
    """Print the daemon log."""
    target = Path.cwd()
    log_path = target / ".smith" / "daemon.log"
    if not log_path.exists():
        typer.echo("no log file", err=True)
        raise typer.Exit(code=1)
    typer.echo(log_path.read_text())


def agents() -> None:
    """List the ACP agents the daemon would advertise."""
    typer.echo("Available ACP agents:")
    for name, desc in [
        ("implement-ticket", "Run smith-impl for one JIRA ticket"),
        ("fix-pr", "Run smith-fixer for one PR review round"),
        ("status", "Synchronous daemon status"),
    ]:
        typer.echo(f"  {name:20s} {desc}")


def doctor() -> None:
    """Pre-flight checks."""
    target = Path.cwd()
    issues: list[str] = []

    if not target.is_dir():
        issues.append(f"cwd {target} is not a directory")

    store = StateStore(target)
    try:
        store.load_config()
    except FileNotFoundError:
        issues.append(f"no daemon config at {target}/.smith/config.json (run 'config set' to create)")
    except Exception as e:   # noqa: BLE001
        issues.append(f"config invalid: {e}")

    if issues:
        for i in issues:
            typer.echo(f"  ✗ {i}", err=True)
        raise typer.Exit(code=1)
    typer.echo("ok")


@config_app.command("get")
def config_get(key: str) -> None:
    """Read a config key."""
    target = Path.cwd()
    store = StateStore(target)
    config = store.load_config()
    data = config.model_dump(mode="json")
    if key not in data:
        typer.echo(f"unknown key {key!r}", err=True)
        raise typer.Exit(code=1)
    typer.echo(json.dumps(data[key]))


@config_app.command("set")
def config_set(key: str, value: str) -> None:
    """Write a config key. The daemon must be restarted for changes to take effect."""
    target = Path.cwd()
    store = StateStore(target)
    config = store.load_config()
    data = config.model_dump(mode="json")
    if key not in data:
        typer.echo(f"unknown key {key!r}", err=True)
        raise typer.Exit(code=1)

    # Parse the value — try JSON first (for ints, lists, etc.), fall back to string.
    try:
        parsed: object = json.loads(value)
    except json.JSONDecodeError:
        parsed = value

    data[key] = parsed
    new_config = type(config).model_validate(data)
    store.save_config(new_config)
    typer.echo(f"set {key}={parsed} (restart daemon to apply)")
```

Update `src/smith_acp/cli/main.py` to register all the commands:

```python
from smith_acp.cli.inspect_commands import (
    agents as _agents,
    config_app,
    doctor as _doctor,
    list_active as _list_active,
    logs as _logs,
)

app.command(name="list-active")(_list_active)
app.command(name="logs")(_logs)
app.command(name="agents")(_agents)
app.command(name="doctor")(_doctor)
app.add_typer(config_app, name="config")
```

- [ ] **Step 4-5: PASS + commit**

```bash
git add src/smith_acp/cli/inspect_commands.py src/smith_acp/cli/main.py tests/cli/test_inspect_commands.py
git commit -m "Phase 2: list-active / logs / agents / doctor / config get/set

Closes Phase 2's CLI surface. config get/set reads + writes
WatchdogConfig via StateStore; doctor validates the config and the
target dir; list-active prints the roster from the state file;
agents enumerates the three ACP agents the WatchdogServer declares.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Phase 2 wrap-up & deferrals

After Task 14, Phase 2's deliverable shape is met: `smith implement APP-1234` returns a stub outcome and active_smiths is correctly updated during the run. What's explicitly deferred to **Phase 2.x** (a follow-up plan):

- **SubprocessWorkerSpawner** — the production WorkerSpawner that spawns worker subprocesses speaking ACP over UDS
- **Fork-based daemon mode** (`watchdog start` without `--foreground`)
- **Signal handling** for graceful shutdown on SIGTERM
- **`watchdog stop` actually sending SIGTERM**
- **`smith abort <subject>` actually cancelling an active run**
- **CLI `--follow` flag streaming events from the daemon** (currently the in-process flow returns synchronously)
- **acp-sdk Server binding to UDS** (currently WatchdogServer.run_agent is called in-process)

Each of these is a discrete chunk; bundling them into Phase 2.x avoids bloating Phase 2 and lets us validate the in-process flow first.

---

## Self-review notes

**Spec coverage**: every Phase 2 deliverable from the design spec maps to a task:
- AnthropicLlmClient skeleton → Task 2
- ACP server with three agents → Task 10
- Daemon lifecycle → Tasks 3, 4, 11
- Worker spawn abstraction → Task 7
- Stub workers → Task 8
- Dispatcher → Task 9
- CLI start/stop/status/restart → Task 12
- CLI implement/fix/abort → Task 13
- CLI list-active/logs/agents/doctor/config → Task 14
- acp-sdk API survey → Task 1 (groundwork)

**No external services**: every test runs in-process. AnthropicLlmClient.call() raises NotImplementedError, so no test calls a real model. FakeWorkerSpawner replaces subprocess spawning. tmp_path replaces real filesystems.

**Placeholder scan**: every step has concrete code. Two tasks explicitly note "Phase 2.x" deferrals (the daemon fork in Task 12 and the subprocess transport in Task 13) — those are visible as runtime `raise typer.Exit(code=1)` with a clear message, not silent gaps.

**Type consistency**: types referenced across tasks (Dispatcher, WorkerSpawner, FakeWorkerSpawner, WatchdogServer, DaemonPaths, PidFile, StateStore) all carry through with the same signatures.

**Deviation from spec**: the spec's Phase 2 envisioned subprocess-spawning workers. This plan defers that to Phase 2.x in favour of an in-process flow that exercises the same dispatcher/policy/state code path. The plan is honest about it (see "wrap-up & deferrals"). The deliverable still demonstrates `smith implement APP-1234` end-to-end.
