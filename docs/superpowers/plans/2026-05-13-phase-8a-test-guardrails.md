# Phase 8a — Test Guardrails Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Install two layers of test guardrails so subsequent phases (8b, 8c, 8d, 8e) can land real production wiring with confidence that no test ever reaches a real external service.

**Architecture:** Two belts, leveraging existing pytest plugins instead of rolling our own machinery.

1. **Network blocker — `pytest-socket`** disables AF_INET/AF_INET6 socket creation in tests. AF_UNIX remains allowed (it's local-only by definition; needed for daemon-socket tests).
2. **Subprocess argv denylist** — an autouse pytest fixture that wraps the stdlib subprocess + asyncio surfaces. The wrapper inspects argv: if it matches a network-going command (`gh`, `curl`, `wget`, `ssh`, `scp`, or `git {push,fetch,pull,clone,ls-remote,remote}`), the call raises `ExternalCallBlockedError`. Otherwise it delegates to the real implementation. This stays as a small custom guard because pytest-subprocess's match-priority semantics (FIFO) make it awkward to use as the autouse layer while still letting per-test mocking take precedence.

For per-test mocking in Phases 8b+, production-wrapper tests will use existing libraries:
- **`pytest-subprocess`** (`fp` fixture) — register canned subprocess responses and assert on `fp.calls`. Its patching shadows the autouse guard for the test's lifetime, with LIFO teardown restoring it after.
- **`pytest-mock`** (`mocker` fixture) — generic patching for module-level stuff like `claude_agent_sdk.query` (the SDK itself spawns Claude Code as a subprocess; patching at the `query` level prevents that subprocess entirely).

**No test changes outside the new conftest.** All 333 existing tests must keep passing after 8a lands. The argv denylist is narrow: only commands that talk to external services are blocked. Local `git init`/`add`/`commit` on tmp_path (14 existing call sites) flows through untouched.

---

## File structure

| File | Responsibility |
|---|---|
| `pyproject.toml` | Add `pytest-socket`, `pytest-subprocess`, `pytest-mock` to dev deps |
| `src/smith_acp/testing/__init__.py` | Package marker |
| `src/smith_acp/testing/external_call_blocked_error.py` | `ExternalCallBlockedError` exception |
| `src/smith_acp/testing/network_argv_denylist.py` | Pure function `is_network_command(argv)` |
| `src/smith_acp/testing/subprocess_guard.py` | `install_guards(monkeypatch)` — wraps subprocess + asyncio surfaces |
| `tests/conftest.py` | `disable_socket(allow_unix_socket=True)` + autouse `_block_external_subprocess` |
| `tests/testing/__init__.py` | Empty |
| `tests/testing/test_network_argv_denylist.py` | Tests for the pure denylist function |
| `tests/testing/test_subprocess_guard.py` | Tests for `install_guards` against the real subprocess module surface |
| `tests/testing/test_guardrails_smoke.py` | Black-box end-to-end smoke: real `gh`/`curl` blocked; local `git init` works; AF_INET blocked; AF_UNIX works |
| `tests/testing/test_pytest_subprocess_integration.py` | Smoke: `fp` fixture from `pytest-subprocess` works as expected when wrapping a blocked argv |

Why under `src/smith_acp/testing/` rather than embedded in conftest: the denylist + guard installer are *library code* — pure, typed, importable, pyright-checked. `conftest.py` is the thin wiring that consumes them.

---

## Design notes

### Why custom autouse instead of using `pytest-subprocess` for the global block

`pytest-subprocess` matches registered patterns FIFO (first-registered wins). If the autouse fixture registers `["gh", fp.any()]` → raise, then a per-test `fp.register(["gh", "pr", "create"], stdout=...)` from a wrapper test would *not* take precedence — the autouse's catch-all would still match first.

We could work around it (manipulate registration order, use `keep_last_process`, etc.) but the resulting code is more contorted than the small custom wrapper. Two layers, doing two jobs:
- **Autouse argv-denylist** (custom, ~30 LOC): blanket safety net, never bypassed accidentally
- **`fp` fixture** (library): explicit per-test mocking; shadows the autouse wrapper for that test via standard monkeypatch LIFO teardown

LIFO teardown matters: when `fp` patches `subprocess.Popen`, it replaces whatever the autouse installed; on test teardown, `fp` un-patches first, then the autouse un-patches. The autouse re-asserts for the next test.

### Why argv-denylist and not full subprocess block

Existing tests legitimately use `subprocess.run(["git", "init", ...])` for tmp-path repo setup (14 such calls in Phase 3+5 tests). Blocking *all* subprocess would break them. Argv-denylist is narrow: only commands that, by definition, talk over the network are blocked.

| Command | Blocked? |
|---|---|
| `gh ...` | Yes |
| `curl`, `wget`, `ssh`, `scp` | Yes |
| `git push`, `fetch`, `pull`, `clone`, `ls-remote`, `remote ...` | Yes |
| `git init`, `add`, `commit`, `log`, `diff`, `config`, `rev-parse`, `merge-base`, ... | No |
| `true`, `python`, anything else | No |

### Why AF_UNIX stays allowed

AF_UNIX sockets are filesystem-bound and cannot reach the network. Existing daemon-socket tests use them. `pytest-socket`'s `disable_socket(allow_unix_socket=True)` is the documented configuration.

---

### Task 1: ExternalCallBlockedError + network_argv_denylist pure function

- [ ] **Files**:
  - Create: `src/smith_acp/testing/__init__.py` (empty)
  - Create: `src/smith_acp/testing/external_call_blocked_error.py`
  - Create: `src/smith_acp/testing/network_argv_denylist.py`
  - Create: `tests/testing/__init__.py` (empty)
  - Create: `tests/testing/test_network_argv_denylist.py`

- [ ] **Source** — `external_call_blocked_error.py`:

```python
"""ExternalCallBlockedError — raised when a network-going subprocess is blocked in tests."""
from __future__ import annotations

from collections.abc import Sequence


class ExternalCallBlockedError(Exception):
    """Test guard intercepted an external-service subprocess invocation."""

    def __init__(self, *, argv: Sequence[str]) -> None:
        super().__init__(
            f"external-service subprocess blocked in tests: argv={list(argv)!r}. "
            "Use the `fp` fixture (pytest-subprocess) to mock this call."
        )
        self.argv = tuple(argv)
```

- [ ] **Source** — `network_argv_denylist.py`:

```python
"""Pure function: classify a subprocess argv as network-going or local-only."""
from __future__ import annotations

from collections.abc import Sequence

_NETWORK_COMMANDS: frozenset[str] = frozenset({
    "gh", "curl", "wget", "ssh", "scp",
})

_NETWORK_GIT_SUBCOMMANDS: frozenset[str] = frozenset({
    "push", "fetch", "pull", "clone", "ls-remote", "remote",
})


def is_network_command(argv: Sequence[str]) -> bool:
    """Return True if argv invokes a command that talks over the network."""
    if not argv:
        return False
    cmd = argv[0]
    # Strip a leading path (e.g. /usr/local/bin/gh → gh)
    if "/" in cmd:
        cmd = cmd.rsplit("/", 1)[-1]
    if cmd in _NETWORK_COMMANDS:
        return True
    if cmd == "git" and len(argv) > 1 and argv[1] in _NETWORK_GIT_SUBCOMMANDS:
        return True
    return False
```

- [ ] **Test**:

```python
"""Tests for is_network_command."""
from __future__ import annotations

import pytest

from smith_acp.testing.network_argv_denylist import is_network_command


class TestIsNetworkCommand:
    @pytest.mark.parametrize("argv", [
        ["gh", "pr", "create"],
        ["gh"],
        ["/usr/local/bin/gh", "pr", "create"],
        ["curl", "https://example.com"],
        ["wget", "https://x.y"],
        ["ssh", "host"],
        ["scp", "a", "b"],
        ["git", "push", "origin"],
        ["git", "fetch"],
        ["git", "pull"],
        ["git", "clone", "git@x"],
        ["git", "ls-remote"],
        ["git", "remote", "add", "origin", "x"],
    ])
    def test_blocks_network(self, argv: list[str]) -> None:
        assert is_network_command(argv) is True

    @pytest.mark.parametrize("argv", [
        ["git", "init"],
        ["git", "add", "."],
        ["git", "commit", "-m", "x"],
        ["git", "log"],
        ["git", "diff"],
        ["git", "config", "user.email", "x"],
        ["git", "rev-parse", "HEAD"],
        ["git", "merge-base", "HEAD", "main"],
        ["git", "status"],
        ["git", "branch"],
        ["git"],
        ["true"],
        ["false"],
        ["python", "-c", "print(1)"],
        ["bash", "-c", "echo hi"],
        ["uv", "run", "pytest"],
    ])
    def test_allows_local(self, argv: list[str]) -> None:
        assert is_network_command(argv) is False

    def test_empty(self) -> None:
        assert is_network_command([]) is False
```

- [ ] **Verify + commit** with subject "Phase 8a P8a-T1: ExternalCallBlockedError + network_argv_denylist".

---

### Task 2: subprocess_guard.install_guards

A small module with one function that installs argv-denylist wrappers around the stdlib subprocess + asyncio surfaces via `monkeypatch`. Called by the autouse fixture in `conftest.py`.

- [ ] **Files**:
  - Create: `src/smith_acp/testing/subprocess_guard.py`
  - Create: `tests/testing/test_subprocess_guard.py`

- [ ] **Source** — `subprocess_guard.py`:

```python
"""Subprocess argv guard — block network-going subprocess calls in tests.

install_guards(monkeypatch) wraps the standard subprocess + asyncio
surfaces. Each wrapper inspects argv: if it matches a network-going
command, raises ExternalCallBlockedError. Otherwise delegates to the
original implementation.

Production-wrapper tests in later phases use pytest-subprocess (fp
fixture) for per-test mocking. fp's patches shadow these wrappers via
standard monkeypatch LIFO; on teardown, the wrappers re-assert.
"""
from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from typing import Any

from smith_acp.testing.external_call_blocked_error import ExternalCallBlockedError
from smith_acp.testing.network_argv_denylist import is_network_command


def _coerce_argv(args: Any) -> Sequence[str]:  # noqa: ANN401
    """subprocess accepts list[str] | tuple | str (shell=True). Normalise to list[str]."""
    if isinstance(args, str):
        return [args]
    if isinstance(args, list | tuple):
        return [str(a) for a in args]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    return []


def _wrap_sync(original: Callable[..., Any]) -> Callable[..., Any]:
    def wrapper(args: Any, *rest: Any, **kwargs: Any) -> Any:  # noqa: ANN401
        argv = _coerce_argv(args)
        if is_network_command(argv):
            raise ExternalCallBlockedError(argv=argv)
        return original(args, *rest, **kwargs)
    return wrapper


def _wrap_async_exec(original: Callable[..., Any]) -> Callable[..., Any]:
    async def wrapper(*args: str, **kwargs: Any) -> Any:  # noqa: ANN401
        if is_network_command(list(args)):
            raise ExternalCallBlockedError(argv=list(args))
        return await original(*args, **kwargs)
    return wrapper


def install_guards(monkeypatch: Any) -> None:  # noqa: ANN401
    """Install the guards on subprocess + asyncio surfaces.

    Caller owns the monkeypatch lifetime (the autouse fixture in conftest.py).
    """
    import asyncio

    monkeypatch.setattr(subprocess, "run", _wrap_sync(subprocess.run))
    monkeypatch.setattr(subprocess, "Popen", _wrap_sync(subprocess.Popen))
    monkeypatch.setattr(subprocess, "call", _wrap_sync(subprocess.call))
    monkeypatch.setattr(subprocess, "check_call", _wrap_sync(subprocess.check_call))
    monkeypatch.setattr(subprocess, "check_output", _wrap_sync(subprocess.check_output))
    monkeypatch.setattr(
        asyncio, "create_subprocess_exec",
        _wrap_async_exec(asyncio.create_subprocess_exec),
    )
```

- [ ] **Test** — `test_subprocess_guard.py`:

```python
"""Tests for install_guards — block network argv, pass local through."""
from __future__ import annotations

import asyncio
import subprocess

import pytest

from smith_acp.testing.external_call_blocked_error import ExternalCallBlockedError
from smith_acp.testing.subprocess_guard import install_guards


class TestInstallGuardsSync:
    def test_blocks_gh(self, monkeypatch: pytest.MonkeyPatch) -> None:
        install_guards(monkeypatch)
        with pytest.raises(ExternalCallBlockedError):
            subprocess.run(["gh", "pr", "create"])

    def test_blocks_git_push(self, monkeypatch: pytest.MonkeyPatch) -> None:
        install_guards(monkeypatch)
        with pytest.raises(ExternalCallBlockedError):
            subprocess.run(["git", "push", "origin", "main"])

    def test_allows_local_git(self, monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:  # noqa: ANN001
        install_guards(monkeypatch)
        result = subprocess.run(
            ["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True,
        )
        assert result.returncode == 0
        assert (tmp_path / ".git").is_dir()

    def test_allows_true(self, monkeypatch: pytest.MonkeyPatch) -> None:
        install_guards(monkeypatch)
        result = subprocess.run(["true"])
        assert result.returncode == 0


class TestInstallGuardsAsync:
    @pytest.mark.asyncio
    async def test_blocks_gh(self, monkeypatch: pytest.MonkeyPatch) -> None:
        install_guards(monkeypatch)
        with pytest.raises(ExternalCallBlockedError):
            await asyncio.create_subprocess_exec("gh", "pr", "list")

    @pytest.mark.asyncio
    async def test_allows_local(self, monkeypatch: pytest.MonkeyPatch) -> None:
        install_guards(monkeypatch)
        proc = await asyncio.create_subprocess_exec(
            "true",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await proc.communicate()
        assert proc.returncode == 0
```

- [ ] **Verify + commit** with subject "Phase 8a P8a-T2: subprocess_guard.install_guards".

---

### Task 3: Add deps, conftest.py wiring, smoke tests, pytest-subprocess integration check

- [ ] **Files**:
  - Modify: `pyproject.toml` (add three dev deps)
  - Create: `tests/conftest.py`
  - Create: `tests/testing/test_guardrails_smoke.py`
  - Create: `tests/testing/test_pytest_subprocess_integration.py`

- [ ] **Step 1 — Add deps**:
  ```bash
  cd /Users/lukas.rieger/StudioProjects/smith-agent-acp
  uv add --dev pytest-socket pytest-subprocess pytest-mock
  ```
  Confirm `pyproject.toml` and `uv.lock` updated.

- [ ] **Step 2 — Create `tests/conftest.py`**:

```python
"""Root-level test guardrails.

Two belts prevent tests from accidentally calling real external services:

  1. Network sockets: AF_INET/AF_INET6 disabled at the socket layer via
     pytest-socket. AF_UNIX remains allowed (it's local-only and required
     for daemon-socket tests).

  2. Subprocess argv: any subprocess invocation whose argv matches a
     known network-going command (gh, curl, wget, ssh, git push, ...)
     is blocked by an autouse monkeypatch wrapper.

Tests that exercise a wrapper around an external service use the
pytest-subprocess `fp` fixture for per-test mocking. fp's patches
shadow the autouse wrapper via standard monkeypatch LIFO teardown.
"""
from __future__ import annotations

import pytest
from pytest_socket import disable_socket

from smith_acp.testing.subprocess_guard import install_guards


# Disable AF_INET/AF_INET6 sockets process-wide; AF_UNIX stays allowed.
disable_socket(allow_unix_socket=True)


@pytest.fixture(autouse=True)
def _block_external_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    """Autouse: block subprocess calls whose argv is a network-going command."""
    install_guards(monkeypatch)
```

- [ ] **Step 3 — Smoke tests** in `tests/testing/test_guardrails_smoke.py`:

```python
"""End-to-end smoke: confirm the guards are wired in conftest."""
from __future__ import annotations

import asyncio
import os
import socket
import subprocess
from pathlib import Path

import pytest

from smith_acp.testing.external_call_blocked_error import ExternalCallBlockedError


class TestSubprocessGuardrails:
    def test_gh_subprocess_blocked(self) -> None:
        with pytest.raises(ExternalCallBlockedError):
            subprocess.run(["gh", "pr", "create"])

    def test_curl_subprocess_blocked(self) -> None:
        with pytest.raises(ExternalCallBlockedError):
            subprocess.run(["curl", "https://example.com"])

    def test_git_push_blocked(self) -> None:
        with pytest.raises(ExternalCallBlockedError):
            subprocess.run(["git", "push", "origin", "main"])

    @pytest.mark.asyncio
    async def test_async_gh_blocked(self) -> None:
        with pytest.raises(ExternalCallBlockedError):
            await asyncio.create_subprocess_exec("gh", "pr", "list")

    def test_local_git_init_works(self, tmp_path: Path) -> None:
        result = subprocess.run(
            ["git", "init", "-q", "-b", "main"],
            cwd=tmp_path,
            check=True,
        )
        assert result.returncode == 0
        assert (tmp_path / ".git").is_dir()


class TestSocketGuardrails:
    def test_inet_socket_blocked(self) -> None:
        from pytest_socket import SocketBlockedError
        with pytest.raises(SocketBlockedError):
            socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    def test_unix_socket_allowed(self, tmp_path: Path) -> None:
        sock_path = tmp_path / "s.sock"
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        cwd = Path.cwd()
        try:
            os.chdir(tmp_path)
            s.bind(sock_path.name)
        finally:
            os.chdir(cwd)
            s.close()
        assert sock_path.exists()
```

- [ ] **Step 4 — pytest-subprocess integration smoke** in `tests/testing/test_pytest_subprocess_integration.py`:

This validates that pytest-subprocess's `fp` fixture correctly shadows our autouse guard, letting wrapper tests in Phase 8b+ mock `gh`/`curl`/`git push` without the autouse blocking them.

```python
"""Confirm pytest-subprocess's `fp` fixture shadows the autouse argv guard.

Phase 8b+ production-wrapper tests will use `fp` to mock gh/git/etc.
This test verifies the layering works end-to-end before any wrapper
tests rely on it.
"""
from __future__ import annotations

import asyncio
import subprocess

import pytest
from pytest_subprocess.fake_process import FakeProcess


class TestPytestSubprocessShadowsGuard:
    def test_fp_can_mock_blocked_gh(self, fp: FakeProcess) -> None:
        """fp.register replaces subprocess.run; the autouse guard is bypassed for this test."""
        fp.register(["gh", "pr", "create"], stdout=b"https://github.com/x/y/pull/1\n")
        result = subprocess.run(
            ["gh", "pr", "create"],
            capture_output=True,
        )
        assert result.stdout == b"https://github.com/x/y/pull/1\n"
        assert ["gh", "pr", "create"] in fp.calls

    def test_fp_can_mock_blocked_git_push(self, fp: FakeProcess) -> None:
        fp.register(["git", "push", "origin", "main"], returncode=0)
        result = subprocess.run(
            ["git", "push", "origin", "main"],
            capture_output=True,
        )
        assert result.returncode == 0

    @pytest.mark.asyncio
    async def test_fp_works_with_async_exec(self, fp: FakeProcess) -> None:
        fp.register(["gh", "pr", "list"], stdout=b"[]\n")
        proc = await asyncio.create_subprocess_exec(
            "gh", "pr", "list",
            stdout=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        assert stdout == b"[]\n"


class TestPytestMockAvailable:
    """Smoke: pytest-mock's mocker fixture is wired and works."""

    def test_mocker_patches_attribute(self, mocker) -> None:  # noqa: ANN001
        import smith_acp.testing.network_argv_denylist as mod
        mocker.patch.object(mod, "is_network_command", return_value=False)
        assert mod.is_network_command(["gh"]) is False
```

- [ ] **Step 5 — Verify existing 333 tests still pass**:
  Run `uv run pytest -q`. Expected: 333 pre-existing + ~30 new = ~363, all green. If any pre-existing test fails, investigate immediately (likely a previously-overlooked external call that the guard correctly caught).

- [ ] **Step 6 — Verify pyright + ruff**:
  - `uv run pyright src/ tests/` — clean
  - `uv run ruff check src/ tests/` — clean

- [ ] **Verify + commit** with subject "Phase 8a P8a-T3: pytest-socket + pytest-subprocess + pytest-mock wiring".

---

### Task 4: Phase-level review

After T1-T3 land:

- [ ] Run `uv run pytest -q` — confirm all green.
- [ ] Run `uv run pyright src/ tests/` — clean.
- [ ] Run `uv run ruff check src/ tests/` — clean.
- [ ] Dispatch a phase-level review subagent: verify guards are autouse, network is blocked, subprocess is blocked-by-argv, AF_UNIX still works, local `git init` still works, existing 333 tests still pass, `fp` fixture is available and shadows the guard as expected.

---

## Self-review

**Spec coverage**: Phase 8a delivers the test guardrails — the keystone for Phases 8b/8c/8d/8e. The plan leverages three existing pytest plugins (`pytest-socket`, `pytest-subprocess`, `pytest-mock`) and adds a small custom autouse guard so production-wrapper tests in later phases can mock subprocess explicitly via `fp` while the guard remains the always-on safety net.

**Belts**: two belts (network sockets + subprocess argv). Either alone is insufficient — `gh` runs as a subprocess but talks via the network; pytest-socket alone doesn't catch it because the child process has its own sockets. The argv denylist catches it before exec. The socket belt is the backstop for Python-level libs (httpx, requests, etc.).

**Why custom autouse + library fixtures, not all library**: `pytest-subprocess`'s FIFO match priority means autouse-registered raises would always win over per-test registrations. Two layers — small custom guard for blanket safety, library fixtures for explicit per-test mocking — is the cleanest fit.

**Layering**: guards live in `src/smith_acp/testing/` as library code, pyright-checked and unit-tested. `tests/conftest.py` is thin glue.

**Backwards compatibility**: existing 333 tests must keep passing. The argv denylist is narrow enough that no current test uses a blocked command. AF_UNIX-using tests work because pytest-socket is configured with `allow_unix_socket=True`.
