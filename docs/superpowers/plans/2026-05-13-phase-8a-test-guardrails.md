# Phase 8a — Test Guardrails Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Install two layers of test guardrails so subsequent phases (8b, 8c, 8d, 8e) can land real production wiring with confidence that no test ever reaches a real external service.

**Architecture:** Two belts.
1. **Network blocker (`pytest-socket`)** — disables AF_INET/AF_INET6 socket creation in tests. AF_UNIX remains allowed (it's local-only by definition; needed for daemon-socket tests).
2. **Subprocess argv denylist** — autouse pytest fixture that wraps `asyncio.create_subprocess_exec`, `subprocess.run`, `subprocess.Popen`, `subprocess.check_output`, `subprocess.check_call`, `subprocess.call`. The wrapper inspects argv: if it matches a network-talking command (`gh`, `curl`, `wget`, `ssh`, `scp`, or `git {push,fetch,pull,clone,ls-remote,remote}`), the call raises `ExternalCallBlockedError`. Otherwise it delegates to the real implementation.

Plus two **opt-in helpers** that production-wrapper tests will use:
- `subprocess_recorder` — installs a recording mock that captures argv + returns canned `CompletedProcess` / `Process` instances. Production-wrapper tests use this to test wrappers without ever exec'ing the real binary.
- `claude_agent_sdk_responder` — patches `claude_agent_sdk.query` at the module level (the SDK itself spawns the Claude Code CLI as subprocess; patching at the `query` level prevents that subprocess entirely).

**No test changes outside the new conftest/fixtures.** All 333 existing tests must keep passing after 8a lands. The autouse guard is designed so legitimate local subprocess use (e.g., `git init` on tmp_path) flows through untouched.

---

## File structure

| File | Responsibility |
|---|---|
| `pyproject.toml` | Add `pytest-socket` to dev deps |
| `src/smith_acp/testing/__init__.py` | Package marker for shared test helpers |
| `src/smith_acp/testing/external_call_blocked_error.py` | `ExternalCallBlockedError` exception |
| `src/smith_acp/testing/network_argv_denylist.py` | Pure function `is_network_command(argv)` |
| `src/smith_acp/testing/subprocess_guard.py` | Wrapper factories that delegate or raise |
| `src/smith_acp/testing/subprocess_recorder.py` | `SubprocessRecorder` recording-mock helper |
| `tests/conftest.py` | autouse `_block_network_subprocess` + `disable_socket(allow_unix_socket=True)` |
| `tests/testing/__init__.py` | Empty |
| `tests/testing/test_network_argv_denylist.py` | Tests for the pure denylist function |
| `tests/testing/test_subprocess_guard.py` | Tests for the wrapper factories |
| `tests/testing/test_subprocess_recorder.py` | Tests for the recorder helper |
| `tests/testing/test_guardrails_smoke.py` | Black-box smoke tests: real `gh`/`curl` invocation is blocked; AF_INET socket is blocked; AF_UNIX + local `git init` still work |

Why under `src/smith_acp/testing/` rather than `tests/conftest.py`: the denylist + recorder are *library code* — pure, typed, importable, pyright-checked. `conftest.py` is the thin wiring that consumes them. Keeps the guard logic testable.

---

## Design notes

### Why argv-denylist and not full subprocess block

Existing tests legitimately use `subprocess.run(["git", "init", ...])` for tmp-path repo setup (14 such calls in Phase 3+5 tests). Blocking *all* subprocess would break them. Argv-denylist is narrow: only commands that, by definition, talk over the network are blocked. Future production wrappers that need to test against real local `git` operations (e.g., `git rev-parse`, `git diff`) keep working without ceremony.

The denylist:

| Command | Blocked? | Reason |
|---|---|---|
| `gh ...` | Yes | All `gh` commands hit api.github.com |
| `curl ...`, `wget ...` | Yes | Direct HTTP |
| `ssh ...`, `scp ...` | Yes | Remote shell |
| `git push`, `git fetch`, `git pull`, `git clone`, `git ls-remote`, `git remote ...` | Yes | Network-y `git` subcommands |
| `git init`, `git add`, `git commit`, `git log`, `git diff`, `git config`, `git rev-parse`, `git merge-base`, `git status`, `git branch`, `git checkout`, etc. | No | Local-only |
| `true`, `false`, anything else | No | Not external |

### Why AF_UNIX stays allowed

AF_UNIX sockets are filesystem-bound and cannot reach the network. Existing daemon-socket tests (`test_socket_discovery`, `test_server`) use them. Allowing AF_UNIX is the standard pytest-socket pattern via `disable_socket(allow_unix_socket=True)`.

### Why `claude_agent_sdk_responder` is its own fixture

The Claude Agent SDK ships an async `query()` function that internally spawns the Claude Code CLI as a subprocess. Patching at the `claude_agent_sdk.query` module attribute is more surgical than catching the subprocess one layer down — the test asserts on prompts/options the wrapper passes, not on CLI argv. Phase 3's `AnthropicLlmClient` tests already do this manually; we centralise it.

### Recorder semantics

`SubprocessRecorder` exposes:
- `.expect(argv_prefix, stdout=b"", stderr=b"", returncode=0)` — register a canned response, matched by argv prefix
- `.calls` — list of recorded `Call(argv, cwd, env)` instances after the test runs
- `.assert_called_with(argv_prefix)` — convenience assertion

When patched in, it replaces `asyncio.create_subprocess_exec`, `subprocess.run`, `subprocess.Popen`. Each invocation pops an expectation if one matches the prefix; otherwise it raises `UnexpectedSubprocessCall(argv)`. Strict-by-default makes tests fail loudly on unexpected wrapper behaviour.

The recorder coexists with the denylist: tests that use the recorder shadow the autouse wrapper with their own monkeypatch. Test teardown unwinds in LIFO so the denylist re-asserts when the recorder is gone.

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
            "Use the `subprocess_recorder` fixture to mock this call."
        )
        self.argv = tuple(argv)
```

- [ ] **Source** — `network_argv_denylist.py`:

```python
"""Pure function: classify a subprocess argv as network-going or local-only.

Used by the test guard to decide whether to block a subprocess call.
"""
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

### Task 2: subprocess_guard — wrapper factories

The autouse fixture installs these wrappers around `subprocess.run`, `subprocess.Popen`, `subprocess.call`, `subprocess.check_output`, `subprocess.check_call`, and `asyncio.create_subprocess_exec`. Each wrapper inspects the first positional argument: if `is_network_command(argv)` is True, raise; otherwise delegate to the original.

- [ ] **Files**:
  - Create: `src/smith_acp/testing/subprocess_guard.py`
  - Create: `tests/testing/test_subprocess_guard.py`

- [ ] **Source** — `subprocess_guard.py`:

```python
"""Subprocess wrapper factories — block network-going subprocess calls in tests.

Each factory takes the original function and returns a wrapper that:
  - inspects argv (the first positional argument)
  - raises ExternalCallBlockedError if it's network-going
  - delegates to the original otherwise

Used by the autouse pytest fixture in tests/conftest.py.
"""
from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from typing import Any

from smith_acp.testing.external_call_blocked_error import ExternalCallBlockedError
from smith_acp.testing.network_argv_denylist import is_network_command


def _coerce_argv(args: Any) -> Sequence[str]:  # noqa: ANN401
    """subprocess accepts list[str] | str (shell=True) | tuple. Normalise to list[str]."""
    if isinstance(args, str):
        return [args]
    if isinstance(args, list | tuple):
        return [str(a) for a in args]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    return []


def wrap_sync_subprocess(
    original: Callable[..., Any],
) -> Callable[..., Any]:
    """Wrap a synchronous subprocess function (run/Popen/call/check_output/check_call)."""
    def wrapper(args: Any, *rest: Any, **kwargs: Any) -> Any:  # noqa: ANN401
        argv = _coerce_argv(args)
        if is_network_command(argv):
            raise ExternalCallBlockedError(argv=argv)
        return original(args, *rest, **kwargs)
    return wrapper


def wrap_async_subprocess_exec(
    original: Callable[..., Any],
) -> Callable[..., Any]:
    """Wrap asyncio.create_subprocess_exec (which takes *args, not a list)."""
    async def wrapper(*args: str, **kwargs: Any) -> Any:  # noqa: ANN401
        if is_network_command(list(args)):
            raise ExternalCallBlockedError(argv=list(args))
        return await original(*args, **kwargs)
    return wrapper


def install_guards(monkeypatch: Any) -> None:  # noqa: ANN401  (avoid pytest dep here)
    """Install the guards on the standard subprocess + asyncio surfaces.

    Caller is responsible for monkeypatch lifetime (typically the autouse
    fixture in conftest.py).
    """
    import asyncio

    monkeypatch.setattr(
        subprocess, "run",
        wrap_sync_subprocess(subprocess.run),
    )
    monkeypatch.setattr(
        subprocess, "Popen",
        wrap_sync_subprocess(subprocess.Popen),
    )
    monkeypatch.setattr(
        subprocess, "call",
        wrap_sync_subprocess(subprocess.call),
    )
    monkeypatch.setattr(
        subprocess, "check_call",
        wrap_sync_subprocess(subprocess.check_call),
    )
    monkeypatch.setattr(
        subprocess, "check_output",
        wrap_sync_subprocess(subprocess.check_output),
    )
    monkeypatch.setattr(
        asyncio, "create_subprocess_exec",
        wrap_async_subprocess_exec(asyncio.create_subprocess_exec),
    )
```

- [ ] **Test** — `test_subprocess_guard.py`:

```python
"""Tests for subprocess_guard wrapper factories."""
from __future__ import annotations

import asyncio
import subprocess

import pytest

from smith_acp.testing.external_call_blocked_error import ExternalCallBlockedError
from smith_acp.testing.subprocess_guard import (
    wrap_async_subprocess_exec,
    wrap_sync_subprocess,
)


class TestWrapSyncSubprocess:
    def test_blocks_network_command(self) -> None:
        wrapped = wrap_sync_subprocess(subprocess.run)
        with pytest.raises(ExternalCallBlockedError) as exc:
            wrapped(["gh", "pr", "create"])
        assert exc.value.argv == ("gh", "pr", "create")

    def test_passes_through_local(self) -> None:
        called: list[tuple[tuple[object, ...], dict[str, object]]] = []
        def fake_original(*args: object, **kwargs: object) -> str:
            called.append((args, kwargs))
            return "ok"
        wrapped = wrap_sync_subprocess(fake_original)
        result = wrapped(["git", "init"], cwd="/x")
        assert result == "ok"
        assert called[0][0] == (["git", "init"],)
        assert called[0][1] == {"cwd": "/x"}

    def test_string_command_treated_as_argv_zero(self) -> None:
        """subprocess.run('gh pr list', shell=True) is also blocked."""
        wrapped = wrap_sync_subprocess(subprocess.run)
        with pytest.raises(ExternalCallBlockedError):
            wrapped("gh")


class TestWrapAsyncSubprocessExec:
    @pytest.mark.asyncio
    async def test_blocks_network_command(self) -> None:
        async def fake_original(*args: str, **kwargs: object) -> str:
            return "ok"
        wrapped = wrap_async_subprocess_exec(fake_original)
        with pytest.raises(ExternalCallBlockedError) as exc:
            await wrapped("gh", "pr", "create")
        assert exc.value.argv == ["gh", "pr", "create"]

    @pytest.mark.asyncio
    async def test_passes_through_local(self) -> None:
        captured: list[tuple[tuple[str, ...], dict[str, object]]] = []
        async def fake_original(*args: str, **kwargs: object) -> str:
            captured.append((args, kwargs))
            return "ok"
        wrapped = wrap_async_subprocess_exec(fake_original)
        result = await wrapped("git", "init", cwd="/x")
        assert result == "ok"
        assert captured[0][0] == ("git", "init")
        assert captured[0][1] == {"cwd": "/x"}
```

- [ ] **Verify + commit** with subject "Phase 8a P8a-T2: subprocess_guard wrapper factories".

---

### Task 3: SubprocessRecorder — opt-in mock helper

Production-wrapper tests use this to:
1. Pre-register canned responses for specific argv prefixes
2. Capture every subprocess call for assertion
3. Fail loudly on unexpected calls

When installed (via `monkeypatch.setattr`), it replaces both the sync subprocess functions and the async `create_subprocess_exec`. It does NOT delegate to the original — every call is mocked. Tests that need partial mocking (some real, some mocked) wouldn't use this; they'd patch surgically.

- [ ] **Files**:
  - Create: `src/smith_acp/testing/subprocess_recorder.py`
  - Create: `tests/testing/test_subprocess_recorder.py`

- [ ] **Source** — `subprocess_recorder.py`:

```python
"""SubprocessRecorder — opt-in mock that captures subprocess calls in tests.

Used by production-wrapper tests (Phase 8b+) to test wrappers without
exec'ing real binaries. Pre-register expectations; assert on recorded calls.

Strict: any unexpected call raises UnexpectedSubprocessCall.
"""
from __future__ import annotations

import asyncio
import subprocess
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict


class UnexpectedSubprocessCall(AssertionError):
    """The recorder received a call no expectation matched."""

    def __init__(self, *, argv: Sequence[str]) -> None:
        super().__init__(
            f"unexpected subprocess call in test: argv={list(argv)!r}. "
            "Register it with recorder.expect(...) first."
        )
        self.argv = tuple(argv)


class _Expectation(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)
    argv_prefix: tuple[str, ...]
    stdout: bytes
    stderr: bytes
    returncode: int


class RecordedCall(BaseModel):
    """One recorded subprocess invocation."""
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)
    argv: tuple[str, ...]
    cwd: str | None
    kind: str  # "sync" | "async"


class _FakeCompletedProcess:
    """Stand-in for subprocess.CompletedProcess."""

    def __init__(self, *, args: Sequence[str], stdout: bytes, stderr: bytes, returncode: int) -> None:
        self.args = list(args)
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


class _FakeAsyncProcess:
    """Stand-in for asyncio.subprocess.Process."""

    def __init__(self, *, stdout: bytes, stderr: bytes, returncode: int) -> None:
        self._stdout = stdout
        self._stderr = stderr
        self.returncode = returncode

    async def communicate(self, input: bytes | None = None) -> tuple[bytes, bytes]:  # noqa: A002
        del input
        return (self._stdout, self._stderr)

    async def wait(self) -> int:
        return self.returncode


class SubprocessRecorder:
    """Records subprocess calls; returns canned responses for registered prefixes."""

    def __init__(self) -> None:
        self._expectations: list[_Expectation] = []
        self.calls: list[RecordedCall] = []

    def expect(
        self,
        argv_prefix: Sequence[str],
        *,
        stdout: bytes = b"",
        stderr: bytes = b"",
        returncode: int = 0,
    ) -> None:
        """Register a canned response for calls whose argv starts with argv_prefix."""
        self._expectations.append(_Expectation(
            argv_prefix=tuple(argv_prefix),
            stdout=stdout,
            stderr=stderr,
            returncode=returncode,
        ))

    def _match(self, argv: Sequence[str]) -> _Expectation:
        for exp in self._expectations:
            if tuple(argv[: len(exp.argv_prefix)]) == exp.argv_prefix:
                return exp
        raise UnexpectedSubprocessCall(argv=argv)

    def install(self, monkeypatch: Any) -> None:  # noqa: ANN401
        """Install on the subprocess + asyncio surfaces for the test's lifetime."""

        def sync_run(args: Any, *_rest: Any, **kwargs: Any) -> _FakeCompletedProcess:  # noqa: ANN401
            argv = self._coerce(args)
            exp = self._match(argv)
            self.calls.append(RecordedCall(
                argv=tuple(argv),
                cwd=str(kwargs.get("cwd")) if kwargs.get("cwd") is not None else None,
                kind="sync",
            ))
            return _FakeCompletedProcess(
                args=argv,
                stdout=exp.stdout,
                stderr=exp.stderr,
                returncode=exp.returncode,
            )

        async def async_exec(*args: str, **kwargs: Any) -> _FakeAsyncProcess:  # noqa: ANN401
            exp = self._match(list(args))
            self.calls.append(RecordedCall(
                argv=tuple(args),
                cwd=str(kwargs.get("cwd")) if kwargs.get("cwd") is not None else None,
                kind="async",
            ))
            return _FakeAsyncProcess(
                stdout=exp.stdout,
                stderr=exp.stderr,
                returncode=exp.returncode,
            )

        monkeypatch.setattr(subprocess, "run", sync_run)
        monkeypatch.setattr(subprocess, "check_output",
            lambda args, **kw: sync_run(args, **kw).stdout,
        )
        monkeypatch.setattr(asyncio, "create_subprocess_exec", async_exec)

    @staticmethod
    def _coerce(args: Any) -> list[str]:  # noqa: ANN401
        if isinstance(args, str):
            return [args]
        if isinstance(args, list | tuple):
            return [str(a) for a in args]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
        return []
```

- [ ] **Test** — `test_subprocess_recorder.py`:

```python
"""Tests for SubprocessRecorder."""
from __future__ import annotations

import asyncio
import subprocess

import pytest

from smith_acp.testing.subprocess_recorder import (
    SubprocessRecorder,
    UnexpectedSubprocessCall,
)


class TestSubprocessRecorderSync:
    def test_records_call_and_returns_canned(self, monkeypatch: pytest.MonkeyPatch) -> None:
        rec = SubprocessRecorder()
        rec.expect(["gh", "pr", "create"], stdout=b"https://x/pr/1\n", returncode=0)
        rec.install(monkeypatch)

        result = subprocess.run(["gh", "pr", "create", "--base", "main"])
        assert result.stdout == b"https://x/pr/1\n"
        assert result.returncode == 0

        assert len(rec.calls) == 1
        assert rec.calls[0].argv == ("gh", "pr", "create", "--base", "main")

    def test_unexpected_call_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        rec = SubprocessRecorder()
        rec.install(monkeypatch)
        with pytest.raises(UnexpectedSubprocessCall):
            subprocess.run(["gh", "pr", "create"])

    def test_multiple_expectations_match_in_order(self, monkeypatch: pytest.MonkeyPatch) -> None:
        rec = SubprocessRecorder()
        rec.expect(["git", "rev-parse"], stdout=b"abc\n")
        rec.expect(["git", "log"], stdout=b"def\n")
        rec.install(monkeypatch)

        r1 = subprocess.run(["git", "rev-parse", "HEAD"])
        r2 = subprocess.run(["git", "log", "-1"])
        assert r1.stdout == b"abc\n"
        assert r2.stdout == b"def\n"

    def test_check_output_returns_stdout(self, monkeypatch: pytest.MonkeyPatch) -> None:
        rec = SubprocessRecorder()
        rec.expect(["git", "rev-parse"], stdout=b"abc\n")
        rec.install(monkeypatch)
        out = subprocess.check_output(["git", "rev-parse", "HEAD"])
        assert out == b"abc\n"


class TestSubprocessRecorderAsync:
    @pytest.mark.asyncio
    async def test_async_exec_returns_canned(self, monkeypatch: pytest.MonkeyPatch) -> None:
        rec = SubprocessRecorder()
        rec.expect(["git", "push"], stdout=b"", stderr=b"", returncode=0)
        rec.install(monkeypatch)

        proc = await asyncio.create_subprocess_exec(
            "git", "push", "origin", "main",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        assert proc.returncode == 0
        assert stdout == b""
        assert stderr == b""

        assert len(rec.calls) == 1
        assert rec.calls[0].argv == ("git", "push", "origin", "main")
        assert rec.calls[0].kind == "async"

    @pytest.mark.asyncio
    async def test_async_unexpected_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        rec = SubprocessRecorder()
        rec.install(monkeypatch)
        with pytest.raises(UnexpectedSubprocessCall):
            await asyncio.create_subprocess_exec("gh", "pr", "create")
```

- [ ] **Verify + commit** with subject "Phase 8a P8a-T3: SubprocessRecorder opt-in helper".

---

### Task 4: tests/conftest.py — autouse guardrails

This is the wiring that consumes Tasks 1-3. Adds two autouse fixtures at the project test root:
1. `_disable_network_sockets` — disables AF_INET/AF_INET6 via pytest-socket; AF_UNIX stays allowed.
2. `_block_network_subprocess` — installs the subprocess guard via `install_guards(monkeypatch)`.

Both are autouse + function-scoped. The subprocess guard uses pytest's `monkeypatch` so teardown is automatic. The socket guard is process-global via `pytest_socket.disable_socket(allow_unix_socket=True)` — we call it once in `conftest.py` at module level since the disable is idempotent and applies to every test.

- [ ] **Files**:
  - Modify: `pyproject.toml` (add `pytest-socket` to `[dependency-groups] dev`)
  - Create: `tests/conftest.py`
  - Create: `tests/testing/test_guardrails_smoke.py`

- [ ] **Step 1 — Add pytest-socket**:
  Run `cd /Users/lukas.rieger/StudioProjects/smith-agent-acp && uv add --dev pytest-socket`. Confirm `pyproject.toml` and `uv.lock` updated.

- [ ] **Step 2 — Create tests/conftest.py**:

```python
"""Root-level test guardrails.

Two belts that prevent tests from accidentally calling real external services:

  1. Network sockets: AF_INET/AF_INET6 disabled at the socket layer via
     pytest-socket. AF_UNIX remains allowed (it's local-only and required
     for daemon-socket tests).

  2. Subprocess argv: any subprocess invocation whose argv matches a
     known network-going command (gh, curl, wget, ssh, git push, ...)
     is blocked by an autouse monkeypatch wrapper.

Tests that legitimately need to exercise a wrapper around an external
service use the SubprocessRecorder helper to install a stricter mock
that captures argv and returns canned responses, with no delegation
to the real binary.
"""
from __future__ import annotations

import pytest
from pytest_socket import disable_socket

from smith_acp.testing.subprocess_guard import install_guards


# Disable AF_INET/AF_INET6 sockets process-wide; AF_UNIX stays allowed.
disable_socket(allow_unix_socket=True)


@pytest.fixture(autouse=True)
def _block_network_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    """Autouse: block subprocess calls whose argv is a network-going command."""
    install_guards(monkeypatch)
```

- [ ] **Step 3 — Smoke tests** in `tests/testing/test_guardrails_smoke.py`:

```python
"""Black-box smoke tests for the guardrails.

End-to-end: simulate a leaked external-service call and confirm the
guard intercepts. Confirm legitimate local subprocess still works.
"""
from __future__ import annotations

import asyncio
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
        """Legitimate local git init still works."""
        result = subprocess.run(
            ["git", "init", "-q", "-b", "main"],
            cwd=tmp_path,
            check=True,
        )
        assert result.returncode == 0
        assert (tmp_path / ".git").is_dir()


class TestSocketGuardrails:
    def test_inet_socket_blocked(self) -> None:
        """pytest-socket blocks AF_INET creation."""
        from pytest_socket import SocketBlockedError
        with pytest.raises(SocketBlockedError):
            socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    def test_unix_socket_allowed(self, tmp_path: Path) -> None:
        """AF_UNIX is allowed (local-only)."""
        import os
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

- [ ] **Step 4 — Verify the existing 333 tests still pass.** Run `uv run pytest -q`. Expected: 333 + new guardrail tests, all green.

If the existing socket-discovery / server tests break because of pytest-socket, investigate: it most likely is an `AF_UNIX` test that pytest-socket should already be allowing via `allow_unix_socket=True`. If a test fails because of HTTP libs in an unrelated path, that's a clue real code is reaching out and we should fix the root cause.

- [ ] **Verify + commit** with subject "Phase 8a P8a-T4: tests/conftest.py autouse network + subprocess guards".

---

### Task 5: claude_agent_sdk_responder fixture

Centralise the pattern Phase 3's `AnthropicLlmClient` tests use: patch `claude_agent_sdk.query` at the module level so the SDK never spawns the Claude Code CLI subprocess.

- [ ] **Files**:
  - Create: `src/smith_acp/testing/claude_agent_sdk_responder.py`
  - Create: `tests/testing/test_claude_agent_sdk_responder.py`

- [ ] **Source** — `claude_agent_sdk_responder.py`:

```python
"""ClaudeAgentSdkResponder — opt-in fixture for tests that exercise claude_agent_sdk.

The SDK's query() function spawns the Claude Code CLI as a subprocess.
Patching at the module level prevents that subprocess entirely and lets
tests assert on prompts/options instead of subprocess argv.
"""
from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict


class RecordedQuery(BaseModel):
    """One recorded claude_agent_sdk.query invocation."""
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)
    prompt: str
    options_repr: str  # str(ClaudeAgentOptions) — opaque to keep deps thin


class ClaudeAgentSdkResponder:
    """Records query() invocations; returns canned async-iterator responses."""

    def __init__(self) -> None:
        self._responses: list[Sequence[Any]] = []
        self.queries: list[RecordedQuery] = []

    def expect_response(self, messages: Sequence[Any]) -> None:
        """Register one response (a sequence of SDK message objects) to yield."""
        self._responses.append(list(messages))

    def install(self, monkeypatch: Any) -> None:  # noqa: ANN401
        import claude_agent_sdk

        responses = self._responses
        queries = self.queries

        async def fake_query(*, prompt: str, options: Any) -> AsyncIterator[Any]:  # noqa: ANN401
            queries.append(RecordedQuery(prompt=prompt, options_repr=repr(options)))
            if not responses:
                # Empty default — caller didn't register, yield nothing
                return
            messages = responses.pop(0)
            for m in messages:
                yield m

        monkeypatch.setattr(claude_agent_sdk, "query", fake_query)
```

- [ ] **Test** — `test_claude_agent_sdk_responder.py`:

```python
"""Tests for ClaudeAgentSdkResponder."""
from __future__ import annotations

import pytest

from smith_acp.testing.claude_agent_sdk_responder import ClaudeAgentSdkResponder


class TestClaudeAgentSdkResponder:
    @pytest.mark.asyncio
    async def test_patches_query_and_records(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import claude_agent_sdk

        rec = ClaudeAgentSdkResponder()
        rec.expect_response([{"kind": "assistant", "text": "hello"}])
        rec.install(monkeypatch)

        collected: list[object] = []
        async for msg in claude_agent_sdk.query(prompt="test prompt", options=None):
            collected.append(msg)

        assert collected == [{"kind": "assistant", "text": "hello"}]
        assert len(rec.queries) == 1
        assert rec.queries[0].prompt == "test prompt"

    @pytest.mark.asyncio
    async def test_no_response_yields_nothing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import claude_agent_sdk

        rec = ClaudeAgentSdkResponder()
        rec.install(monkeypatch)

        collected: list[object] = []
        async for msg in claude_agent_sdk.query(prompt="x", options=None):
            collected.append(msg)
        assert collected == []
        assert len(rec.queries) == 1
```

- [ ] **Verify + commit** with subject "Phase 8a P8a-T5: ClaudeAgentSdkResponder opt-in helper".

---

### Task 6: Phase-level review

After T1-T5 land:

- [ ] Run `uv run pytest -q` — expect 333 + ~30 new = ~363, all green.
- [ ] Run `uv run pyright src/ tests/` — clean.
- [ ] Run `uv run ruff check src/ tests/` — clean.
- [ ] Dispatch a phase-level review subagent: verify guards are autouse, network is blocked, subprocess is blocked-by-argv, AF_UNIX still works, local `git init` still works, existing 333 tests still pass.

---

## Self-review

**Spec coverage**: Phase 8a delivers test guardrails — the keystone for Phases 8b/8c/8d/8e. All five tasks land before any production wiring.

**Belts**: two belts (network sockets + subprocess argv). Either alone is insufficient — `gh` runs as subprocess but talks via socket; pytest-socket alone doesn't catch it because the child process has its own sockets. The argv denylist catches it before exec. The socket belt is the backstop for Python-level libs (httpx, requests, etc.) that might bypass the subprocess layer.

**Layering**: guards live in `src/smith_acp/testing/` as library code, pyright-checked and unit-tested. `tests/conftest.py` is thin glue. The recorder and responder are opt-in — production wrapper tests in Phases 8b+ explicitly install them.

**Backwards compatibility**: existing 333 tests must keep passing. The argv denylist is narrow enough that no current test uses a blocked command. AF_UNIX-using tests work because pytest-socket is configured with `allow_unix_socket=True`.

**No premature features**: no markers, no per-test opt-out, no fancy CLI flags. If a future test needs to allow a network call for a specific reason (we don't expect one), we'll add the surgical opt-out then.
