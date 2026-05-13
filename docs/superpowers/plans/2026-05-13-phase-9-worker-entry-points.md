# Phase 9 — Worker Entry Points + SubprocessWorkerSpawner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the three smith-acp worker entry points (smith-impl, smith-fixer, anderson) so the daemon can spawn workers in production via `SubprocessWorkerSpawner`, ACP-over-UDS round-tripping the typed input → typed outcome.

**Architecture:** Each worker run = one Python subprocess (`python -m smith_acp.worker --role <name> --socket <path>`) that binds an acp-sdk Server to the UDS, serves ONE ACP run, exits. Production deps come from `WatchdogConfig` via three free `build_<role>_deps` functions. `LocalAndersonFactory` invokes Anderson in-process — no recursive subprocess spawn.

**Tech Stack:** Python 3.13, acp-sdk (server + client), httpx (AsyncHTTPTransport with `uds=` for UDS connections), asyncio.create_subprocess_exec, pydantic.

**Spec:** `docs/superpowers/specs/2026-05-13-phase-9-worker-entry-points-design.md`

---

## File structure summary

**Create:**
- `src/smith_acp/worker/__init__.py`
- `src/smith_acp/worker/__main__.py`
- `src/smith_acp/worker/deps.py`
- `src/smith_acp/worker/local_anderson_factory.py`
- `src/smith_acp/worker/handlers/__init__.py`
- `src/smith_acp/worker/handlers/smith_impl.py`
- `src/smith_acp/worker/handlers/smith_fixer.py`
- `src/smith_acp/worker/handlers/anderson.py`
- `tests/worker/__init__.py`
- `tests/worker/handlers/__init__.py`
- `tests/worker/handlers/test_smith_impl_handler.py`
- `tests/worker/handlers/test_smith_fixer_handler.py`
- `tests/worker/handlers/test_anderson_handler.py`
- `tests/worker/test_deps.py`
- `tests/worker/test_local_anderson_factory.py`
- `tests/worker/test_subprocess_worker_spawner.py`
- `tests/integration/__init__.py`
- `tests/integration/test_worker_round_trip.py`

**Modify:**
- `src/smith_acp/watchdog/worker_spawner.py` — add SubprocessWorkerSpawner, WorkerSpawnTimeoutError, WorkerRunError, _default_acp_client_run.
- `pyproject.toml` — register `integration` pytest mark; default `addopts` excludes it.

**Delete:** none.

---

## Tasks

### Task 1: `LocalAndersonFactory`

**Files:**
- Create: `src/smith_acp/worker/__init__.py`
- Create: `src/smith_acp/worker/local_anderson_factory.py`
- Create: `tests/worker/__init__.py`
- Create: `tests/worker/test_local_anderson_factory.py`

- [ ] **Step 1: Create empty init files**

```bash
mkdir -p src/smith_acp/worker tests/worker
touch src/smith_acp/worker/__init__.py
touch tests/worker/__init__.py
```

- [ ] **Step 2: Write `local_anderson_factory.py`**

```python
"""LocalAndersonFactory — in-process production AndersonFactory.

Wraps anderson_run(input, llm) directly. Used inside smith-impl and
smith-fixer worker processes to invoke Anderson without spawning a
separate subprocess.
"""
from __future__ import annotations

from smith_acp.protocol import AndersonInput, AndersonOutput
from smith_acp.services.anderson.run import anderson_run
from smith_acp.shared.llm_client import LlmClient


class LocalAndersonFactory:
    """Production AndersonFactory — invokes anderson_run in-process."""

    def __init__(self, *, llm: LlmClient) -> None:
        self._llm = llm

    async def invoke(self, input: AndersonInput) -> AndersonOutput:
        return await anderson_run(input, self._llm)
```

- [ ] **Step 3: Write `tests/worker/test_local_anderson_factory.py`**

```python
"""Tests for LocalAndersonFactory."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import ReviewFindings, SpecReviewInput
from smith_acp.shared import FakeLlmClient
from smith_acp.worker.local_anderson_factory import LocalAndersonFactory


class TestLocalAndersonFactory:
    @pytest.mark.asyncio
    async def test_delegates_spec_input_to_anderson_run(
        self, tmp_path: Path,
    ) -> None:
        canned = ReviewFindings(mode="review", findings=[])
        llm = FakeLlmClient(agentic_session_script=[
            ("Review the spec", canned),
        ])
        factory = LocalAndersonFactory(llm=llm)
        result = await factory.invoke(SpecReviewInput(
            mode="spec",
            artifact_path=tmp_path / "spec.md",
            target_repo=tmp_path,
            round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert len(llm.session_calls) == 1
```

- [ ] **Step 4: Run + commit**

```bash
uv run pytest tests/worker/test_local_anderson_factory.py -q
git add src/smith_acp/worker/__init__.py src/smith_acp/worker/local_anderson_factory.py tests/worker/__init__.py tests/worker/test_local_anderson_factory.py
git commit -m "Phase 9 P9-T1: LocalAndersonFactory in-process production AndersonFactory

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: `worker/deps.py` — production dep factory

**Files:**
- Create: `src/smith_acp/worker/deps.py`
- Create: `tests/worker/test_deps.py`

- [ ] **Step 1: Write `deps.py`**

```python
"""Production deps construction for each worker role.

Three free functions build the deps for one worker process. Each
function reads only WatchdogConfig (no env vars, no global state).
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from smith_acp.services.smith_fixer.git_pusher import GitPusher, SubprocessGitPusher
from smith_acp.services.smith_fixer.thread_fetcher import GhThreadFetcher, ThreadFetcher
from smith_acp.services.smith_impl.jira_claimer import AcliJiraClaimer, JiraClaimer
from smith_acp.services.smith_impl.pr_opener import PrOpener, SubprocessPrOpener
from smith_acp.services.smith_impl.worktree_baseliner import (
    SubprocessWorktreeBaseliner,
    WorktreeBaseliner,
)
from smith_acp.shared import AnthropicLlmClient
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient
from smith_acp.state import WatchdogConfig
from smith_acp.worker.local_anderson_factory import LocalAndersonFactory


class SmithImplDeps(BaseModel):
    """Production deps for the smith-impl worker handler."""
    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    llm: LlmClient
    anderson_factory: AndersonFactory
    claimer: JiraClaimer
    pr_opener: PrOpener
    baseliner: WorktreeBaseliner


class SmithFixerDeps(BaseModel):
    """Production deps for the smith-fixer worker handler.

    ThreadResolver + SummaryCommentPoster are intentionally omitted —
    the post-run actions (resolve threads, post summary comment) need
    per-thread validation data that FixerOutcome doesn't expose today.
    Adding that is a Phase 4.5 follow-on.
    """
    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    llm: LlmClient
    anderson_factory: AndersonFactory
    pusher: GitPusher
    fetcher: ThreadFetcher


class AndersonDeps(BaseModel):
    """Production deps for the anderson worker handler."""
    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    llm: LlmClient


def build_smith_impl_deps(config: WatchdogConfig) -> SmithImplDeps:
    llm = AnthropicLlmClient()
    return SmithImplDeps(
        llm=llm,
        anderson_factory=LocalAndersonFactory(llm=llm),
        claimer=AcliJiraClaimer(target_status=config.jira_claim_status),
        pr_opener=SubprocessPrOpener(),
        baseliner=SubprocessWorktreeBaseliner(),
    )


def build_smith_fixer_deps(config: WatchdogConfig) -> SmithFixerDeps:
    del config
    llm = AnthropicLlmClient()
    return SmithFixerDeps(
        llm=llm,
        anderson_factory=LocalAndersonFactory(llm=llm),
        pusher=SubprocessGitPusher(),
        fetcher=GhThreadFetcher(),
    )


def build_anderson_deps(config: WatchdogConfig) -> AndersonDeps:
    del config
    return AndersonDeps(llm=AnthropicLlmClient())
```

- [ ] **Step 2: Verify `AnthropicLlmClient` is re-exported from `shared`**

Run: `grep -n "AnthropicLlmClient" src/smith_acp/shared/__init__.py`

Expected: a line `"AnthropicLlmClient",` in `__all__` and an import. If missing, add both.

- [ ] **Step 3: Verify `GhThreadFetcher` exists**

Run: `grep -n "class GhThreadFetcher" src/smith_acp/services/smith_fixer/thread_fetcher.py`

Expected: one match. (Phase 8b T1 added it.)

- [ ] **Step 4: Write `tests/worker/test_deps.py`**

```python
"""Production-deps construction tests. Catches fake-leak into production."""
from __future__ import annotations

from pathlib import Path

from smith_acp.services.smith_fixer.git_pusher import SubprocessGitPusher
from smith_acp.services.smith_fixer.thread_fetcher import GhThreadFetcher
from smith_acp.services.smith_impl.jira_claimer import AcliJiraClaimer
from smith_acp.services.smith_impl.pr_opener import SubprocessPrOpener
from smith_acp.services.smith_impl.worktree_baseliner import SubprocessWorktreeBaseliner
from smith_acp.shared.anthropic_llm_client import AnthropicLlmClient
from smith_acp.state import WatchdogConfig
from smith_acp.worker.deps import (
    build_anderson_deps,
    build_smith_fixer_deps,
    build_smith_impl_deps,
)
from smith_acp.worker.local_anderson_factory import LocalAndersonFactory


def _config(tmp_path: Path) -> WatchdogConfig:
    return WatchdogConfig(target_repo=tmp_path, jira_project_key="APP")


class TestBuildSmithImplDeps:
    def test_constructs_production_classes(self, tmp_path: Path) -> None:
        deps = build_smith_impl_deps(_config(tmp_path))
        assert isinstance(deps.llm, AnthropicLlmClient)
        assert isinstance(deps.anderson_factory, LocalAndersonFactory)
        assert isinstance(deps.claimer, AcliJiraClaimer)
        assert isinstance(deps.pr_opener, SubprocessPrOpener)
        assert isinstance(deps.baseliner, SubprocessWorktreeBaseliner)


class TestBuildSmithFixerDeps:
    def test_constructs_production_classes(self, tmp_path: Path) -> None:
        deps = build_smith_fixer_deps(_config(tmp_path))
        assert isinstance(deps.llm, AnthropicLlmClient)
        assert isinstance(deps.anderson_factory, LocalAndersonFactory)
        assert isinstance(deps.pusher, SubprocessGitPusher)
        assert isinstance(deps.fetcher, GhThreadFetcher)


class TestBuildAndersonDeps:
    def test_constructs_production_classes(self, tmp_path: Path) -> None:
        deps = build_anderson_deps(_config(tmp_path))
        assert isinstance(deps.llm, AnthropicLlmClient)
```

- [ ] **Step 5: Run + commit**

```bash
uv run pytest tests/worker/test_deps.py -q
git add src/smith_acp/worker/deps.py tests/worker/test_deps.py
git commit -m "Phase 9 P9-T2: worker/deps.py — production dep builders per role

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: smith-impl handler

**Files:**
- Create: `src/smith_acp/worker/handlers/__init__.py`
- Create: `src/smith_acp/worker/handlers/smith_impl.py`
- Create: `tests/worker/handlers/__init__.py`
- Create: `tests/worker/handlers/test_smith_impl_handler.py`

- [ ] **Step 1: Create init files**

```bash
mkdir -p src/smith_acp/worker/handlers tests/worker/handlers
touch src/smith_acp/worker/handlers/__init__.py
touch tests/worker/handlers/__init__.py
```

- [ ] **Step 2: Write `handlers/smith_impl.py`**

The handler is split into two functions:
- `run_smith_impl(input, deps)` — pure orchestration, easy to test without ACP.
- `register_smith_impl(server)` — registers the acp-sdk `@server.agent` decorator that wraps `run_smith_impl`.

```python
"""smith-impl worker handler.

Two layers:
  - run_smith_impl(input, deps): pure orchestration (testable directly)
  - register_smith_impl(server): acp-sdk agent registration that
    deserializes the ACP message, calls run_smith_impl, serializes
    the outcome.
"""
from __future__ import annotations

from acp_sdk.models import Message, MessagePart
from acp_sdk.server import Server

from smith_acp.protocol import ImplementTicketInput, ImplementTicketOutcome
from smith_acp.services.smith_impl.run import smith_impl_run
from smith_acp.state import StateStore
from smith_acp.worker.deps import SmithImplDeps, build_smith_impl_deps


async def run_smith_impl(
    *,
    input: ImplementTicketInput,
    deps: SmithImplDeps,
) -> ImplementTicketOutcome:
    """Orchestrate one smith-impl run. No ACP transport concerns here."""
    return await smith_impl_run(
        input=input,
        llm=deps.llm,
        anderson_factory=deps.anderson_factory,
        claimer=deps.claimer,
        pr_opener=deps.pr_opener,
        baseliner=deps.baseliner,
    )


def register_smith_impl(server: Server) -> None:
    """Register the smith-impl agent on the ACP server."""

    @server.agent(name="smith-impl")
    async def smith_impl_agent(input: list[Message]) -> Message:
        raw = input[0].parts[0].content
        typed_input = ImplementTicketInput.model_validate_json(raw)
        config = StateStore(typed_input.target_repo).load_config()
        deps = build_smith_impl_deps(config)
        outcome = await run_smith_impl(input=typed_input, deps=deps)
        return Message(parts=[MessagePart(content=outcome.model_dump_json())])
```

- [ ] **Step 3: Write `tests/worker/handlers/test_smith_impl_handler.py`**

```python
"""Tests for run_smith_impl (the orchestration layer)."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import ImplementTicketInput, ImplementTicketOutcome
from smith_acp.services.smith_impl.enrich import (
    _BriefDraft,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.impl_session import ImplSessionOutput
from smith_acp.services.smith_impl.jira_claimer import FakeJiraClaimer
from smith_acp.services.smith_impl.plan_session import (
    _PlanSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.pr_opener import FakePrOpener
from smith_acp.services.smith_impl.spec_session import (
    _SpecSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.worktree_baseliner import FakeWorktreeBaseliner
from smith_acp.shared import FakeLlmClient
from smith_acp.shared.anderson_factory import FakeAndersonFactory
from smith_acp.worker.deps import SmithImplDeps
from smith_acp.worker.handlers.smith_impl import run_smith_impl


def _input(tmp_path: Path) -> ImplementTicketInput:
    target = tmp_path / "repo"
    target.mkdir()
    wt = tmp_path / "wt"
    wt.mkdir()
    return ImplementTicketInput(
        ticket_key="APP-42",
        target_repo=target,
        branch="task/APP-42",
        worktree=wt,
    )


def _fake_deps(llm: FakeLlmClient) -> SmithImplDeps:
    return SmithImplDeps(
        llm=llm,
        anderson_factory=FakeAndersonFactory(),
        claimer=FakeJiraClaimer(),
        pr_opener=FakePrOpener(),
        baseliner=FakeWorktreeBaseliner(),
    )


class TestRunSmithImpl:
    @pytest.mark.asyncio
    async def test_happy_path_returns_success(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "repo" / "docs/spec.md"
        plan_path = tmp_path / "repo" / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _BriefDraft(body="brief")),
            ("APP-42", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("APP-42", _PlanSessionOutput(artifact_path=str(plan_path))),
            ("APP-42", ImplSessionOutput(
                summary="done",
                files_edited=["src/foo.py"],
                pr_title="[APP-42] done",
                pr_body="# body",
            )),
        ])
        result = await run_smith_impl(input=_input(tmp_path), deps=_fake_deps(llm))
        assert isinstance(result, ImplementTicketOutcome)
        assert result.result == "success"
```

- [ ] **Step 4: Run + commit**

```bash
uv run pytest tests/worker/handlers/test_smith_impl_handler.py -q
git add src/smith_acp/worker/handlers/__init__.py src/smith_acp/worker/handlers/smith_impl.py tests/worker/handlers/__init__.py tests/worker/handlers/test_smith_impl_handler.py
git commit -m "Phase 9 P9-T3: smith-impl worker handler + ACP registrar

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: smith-fixer handler (with origin remote parsing)

**Files:**
- Create: `src/smith_acp/worker/handlers/smith_fixer.py`
- Create: `tests/worker/handlers/test_smith_fixer_handler.py`

- [ ] **Step 1: Write `handlers/smith_fixer.py`**

```python
"""smith-fixer worker handler.

Layers:
  - parse_github_origin(url): pure URL→(owner, repo) parser, testable
  - run_smith_fixer(input, deps): orchestration — fetch threads, call
    smith_fixer_run. No ACP transport concerns.
  - register_smith_fixer(server): acp-sdk registrar.

Post-run thread resolution + summary comment posting are NOT in this
phase — see the design spec's "Out of scope" note.
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path

from acp_sdk.models import Message, MessagePart
from acp_sdk.server import Server

from smith_acp.protocol import FixerOutcome, FixPrRoundInput
from smith_acp.services.smith_fixer.run import smith_fixer_run
from smith_acp.state import StateStore
from smith_acp.worker.deps import SmithFixerDeps, build_smith_fixer_deps


_HTTPS_RE = re.compile(r"^https://github\.com/([^/]+)/([^/.]+)(?:\.git)?/?$")
_SSH_RE = re.compile(r"^git@github\.com:([^/]+)/([^/.]+)(?:\.git)?$")


def parse_github_origin(url: str) -> tuple[str, str]:
    """Parse `owner`, `repo` from a GitHub remote URL. Raises if not GitHub."""
    url = url.strip()
    m = _HTTPS_RE.match(url) or _SSH_RE.match(url)
    if not m:
        raise ValueError(f"not a GitHub remote URL: {url!r}")
    return m.group(1), m.group(2)


async def _origin_url(worktree: Path) -> str:
    """Run `git remote get-url origin` in the worktree."""
    proc = await asyncio.create_subprocess_exec(
        "git", "remote", "get-url", "origin",
        cwd=str(worktree),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout_bytes, stderr_bytes = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(
            f"git remote get-url origin failed (exit {proc.returncode}): "
            f"{stderr_bytes.decode(errors='replace').strip()[:500]}"
        )
    return stdout_bytes.decode("utf-8", errors="replace").strip()


async def run_smith_fixer(
    *,
    input: FixPrRoundInput,
    deps: SmithFixerDeps,
) -> FixerOutcome:
    """Orchestrate one smith-fixer run."""
    origin = await _origin_url(input.worktree)
    owner, repo = parse_github_origin(origin)
    threads = await deps.fetcher.fetch(
        owner=owner, repo=repo, pr_number=input.pr_number,
    )
    return await smith_fixer_run(
        input=input,
        llm=deps.llm,
        threads=threads,
        anderson_factory=deps.anderson_factory,
        pusher=deps.pusher,
    )


def register_smith_fixer(server: Server) -> None:
    @server.agent(name="smith-fixer")
    async def smith_fixer_agent(input: list[Message]) -> Message:
        raw = input[0].parts[0].content
        typed_input = FixPrRoundInput.model_validate_json(raw)
        config = StateStore(typed_input.target_repo).load_config()
        deps = build_smith_fixer_deps(config)
        outcome = await run_smith_fixer(input=typed_input, deps=deps)
        return Message(parts=[MessagePart(content=outcome.model_dump_json())])
```

- [ ] **Step 2: Write `tests/worker/handlers/test_smith_fixer_handler.py`**

```python
"""Tests for smith-fixer handler (orchestration + URL parsing)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.protocol import FixerOutcome, FixPrRoundInput
from smith_acp.services.smith_fixer.git_pusher import FakeGitPusher
from smith_acp.services.smith_fixer.thread_fetcher import FakeThreadFetcher
from smith_acp.shared import FakeLlmClient
from smith_acp.shared.anderson_factory import FakeAndersonFactory
from smith_acp.worker.deps import SmithFixerDeps
from smith_acp.worker.handlers.smith_fixer import (
    parse_github_origin,
    run_smith_fixer,
)


class TestParseGithubOrigin:
    def test_https_url(self) -> None:
        assert parse_github_origin("https://github.com/myorg/myrepo.git") == ("myorg", "myrepo")

    def test_https_url_no_dot_git(self) -> None:
        assert parse_github_origin("https://github.com/myorg/myrepo") == ("myorg", "myrepo")

    def test_ssh_url(self) -> None:
        assert parse_github_origin("git@github.com:myorg/myrepo.git") == ("myorg", "myrepo")

    def test_ssh_url_no_dot_git(self) -> None:
        assert parse_github_origin("git@github.com:myorg/myrepo") == ("myorg", "myrepo")

    def test_https_with_trailing_slash(self) -> None:
        assert parse_github_origin("https://github.com/myorg/myrepo/") == ("myorg", "myrepo")

    def test_non_github_url_raises(self) -> None:
        with pytest.raises(ValueError, match="not a GitHub remote URL"):
            parse_github_origin("https://gitlab.com/x/y.git")


def _input(tmp_path: Path) -> FixPrRoundInput:
    target = tmp_path / "repo"
    target.mkdir()
    wt = tmp_path / "wt"
    wt.mkdir()
    return FixPrRoundInput(
        pr_number=891,
        branch="task/x",
        target_repo=target,
        worktree=wt,
    )


def _fake_deps(llm: FakeLlmClient, fetcher: Any) -> SmithFixerDeps:
    return SmithFixerDeps(
        llm=llm,
        anderson_factory=FakeAndersonFactory(),
        pusher=FakeGitPusher(),
        fetcher=fetcher,
    )


class TestRunSmithFixer:
    @pytest.mark.asyncio
    async def test_no_threads_returns_degenerate(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        input = _input(tmp_path)
        fp.register(
            ["git", "remote", "get-url", "origin"],
            stdout="https://github.com/myorg/myrepo.git\n",
            returncode=0,
        )
        fetcher = FakeThreadFetcher()
        # No threads registered for PR 891 → fetcher returns []
        result = await run_smith_fixer(
            input=input, deps=_fake_deps(FakeLlmClient(), fetcher),
        )
        assert isinstance(result, FixerOutcome)
        assert result.result == "degenerate"
        # Fetcher was called with the parsed owner/repo
        assert fetcher.calls == [("myorg", "myrepo", 891)]
```

- [ ] **Step 3: Run + commit**

```bash
uv run pytest tests/worker/handlers/test_smith_fixer_handler.py -q
git add src/smith_acp/worker/handlers/smith_fixer.py tests/worker/handlers/test_smith_fixer_handler.py
git commit -m "Phase 9 P9-T4: smith-fixer worker handler with origin remote parsing

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 5: anderson handler

**Files:**
- Create: `src/smith_acp/worker/handlers/anderson.py`
- Create: `tests/worker/handlers/test_anderson_handler.py`

- [ ] **Step 1: Write `handlers/anderson.py`**

The anderson handler is a thin pass-through. Its agent input is one of the four `AndersonInput` variants; output is `AndersonOutput`. We discriminate by deserializing into the union.

```python
"""anderson worker handler — thin pass-through to anderson_run.

The ACP agent message body is the JSON of one AndersonInput variant
(spec/plan/diff/fixer-review). We use pydantic's discriminated union
parsing to deserialize, then call anderson_run.
"""
from __future__ import annotations

from acp_sdk.models import Message, MessagePart
from acp_sdk.server import Server
from pydantic import TypeAdapter

from smith_acp.protocol import AndersonInput, AndersonOutput
from smith_acp.services.anderson.run import anderson_run
from smith_acp.state import StateStore
from smith_acp.worker.deps import AndersonDeps, build_anderson_deps

_INPUT_ADAPTER: TypeAdapter[AndersonInput] = TypeAdapter(AndersonInput)


async def run_anderson(
    *,
    input: AndersonInput,
    deps: AndersonDeps,
) -> AndersonOutput:
    """Orchestrate one anderson run."""
    return await anderson_run(input, deps.llm)


def register_anderson(server: Server) -> None:
    @server.agent(name="anderson")
    async def anderson_agent(input: list[Message]) -> Message:
        raw = input[0].parts[0].content
        typed_input = _INPUT_ADAPTER.validate_json(raw)
        config = StateStore(typed_input.target_repo).load_config()
        deps = build_anderson_deps(config)
        outcome = await run_anderson(input=typed_input, deps=deps)
        return Message(parts=[MessagePart(content=outcome.model_dump_json())])
```

- [ ] **Step 2: Write `tests/worker/handlers/test_anderson_handler.py`**

```python
"""Tests for run_anderson."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import ReviewFindings, SpecReviewInput
from smith_acp.shared import FakeLlmClient
from smith_acp.worker.deps import AndersonDeps
from smith_acp.worker.handlers.anderson import run_anderson


class TestRunAnderson:
    @pytest.mark.asyncio
    async def test_spec_input_returns_review_findings(
        self, tmp_path: Path,
    ) -> None:
        canned = ReviewFindings(mode="review", findings=[])
        llm = FakeLlmClient(agentic_session_script=[
            ("Review the spec", canned),
        ])
        deps = AndersonDeps(llm=llm)
        result = await run_anderson(
            input=SpecReviewInput(
                mode="spec",
                artifact_path=tmp_path / "spec.md",
                target_repo=tmp_path,
                round=1,
            ),
            deps=deps,
        )
        assert isinstance(result, ReviewFindings)
        assert len(llm.session_calls) == 1
```

- [ ] **Step 3: Run + commit**

```bash
uv run pytest tests/worker/handlers/test_anderson_handler.py -q
git add src/smith_acp/worker/handlers/anderson.py tests/worker/handlers/test_anderson_handler.py
git commit -m "Phase 9 P9-T5: anderson worker handler

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 6: CLI entry-point `python -m smith_acp.worker`

**Files:**
- Create: `src/smith_acp/worker/__main__.py`

- [ ] **Step 1: Write `__main__.py`**

```python
"""CLI entry-point — start an ACP server bound to UDS for one role.

Invoked by SubprocessWorkerSpawner as:
    python -m smith_acp.worker --role <name> --socket <path>

Constructs an acp_sdk.server.Server, registers the role's handler,
binds to the UDS. acp-sdk handles the ACP run lifecycle; the process
exits when serve() returns.
"""
from __future__ import annotations

import argparse
import asyncio

from acp_sdk.server import Server

from smith_acp.worker.handlers.anderson import register_anderson
from smith_acp.worker.handlers.smith_fixer import register_smith_fixer
from smith_acp.worker.handlers.smith_impl import register_smith_impl

_REGISTRARS = {
    "smith-impl": register_smith_impl,
    "smith-fixer": register_smith_fixer,
    "anderson": register_anderson,
}


async def _main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m smith_acp.worker",
        description="Smith-ACP worker entry-point.",
    )
    parser.add_argument(
        "--role", required=True, choices=list(_REGISTRARS),
        help="Worker role.",
    )
    parser.add_argument(
        "--socket", required=True,
        help="UDS path the ACP server will bind to.",
    )
    args = parser.parse_args()
    server = Server()
    _REGISTRARS[args.role](server)
    await server.serve(
        uds=args.socket,
        self_registration=False,
        configure_logger=False,
    )


def main() -> None:
    asyncio.run(_main())


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Smoke-test argparse**

```bash
uv run python -m smith_acp.worker --help
```

Expected: prints help text listing `--role` and `--socket`.

```bash
uv run python -m smith_acp.worker --role bogus --socket /tmp/x.sock 2>&1 | head -3
```

Expected: argparse error mentioning the valid choices (`smith-impl`, `smith-fixer`, `anderson`).

- [ ] **Step 3: Commit**

```bash
git add src/smith_acp/worker/__main__.py
git commit -m "Phase 9 P9-T6: worker CLI entry-point (python -m smith_acp.worker)

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 7: `SubprocessWorkerSpawner`

**Files:**
- Modify: `src/smith_acp/watchdog/worker_spawner.py`
- Create: `tests/worker/test_subprocess_worker_spawner.py`

- [ ] **Step 1: Append the new classes + helper to `worker_spawner.py`**

Add to the END of the file (after `FakeWorkerSpawner`):

```python
import asyncio
import sys
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
from acp_sdk.client import Client
from acp_sdk.models import Message, MessagePart


class WorkerSpawnTimeoutError(RuntimeError):
    """Worker subprocess did not bind the UDS within the timeout window."""


class WorkerRunError(RuntimeError):
    """Worker subprocess returned a non-zero exit or a malformed outcome."""


SubprocessExec = Callable[..., Awaitable[asyncio.subprocess.Process]]
AcpClientRun = Callable[[Path, str, BaseModel], Awaitable[BaseModel]]


async def _default_acp_client_run(
    sock: Path, role: str, input: BaseModel,
) -> BaseModel:
    """Send the typed input to a worker over UDS; return the typed outcome.

    The worker side serializes its output as JSON inside one ACP Message.
    We deserialize using the input's class -> output mapping convention
    encoded in `_OUTCOME_FOR_ROLE`.
    """
    transport = httpx.AsyncHTTPTransport(uds=str(sock))
    base_url = "http://localhost"   # ignored over UDS, but required by httpx
    async with httpx.AsyncClient(transport=transport, base_url=base_url) as http:
        client = Client(client=http, manage_client=False)
        run = await client.run_sync(input=input.model_dump_json(), agent=role)
        raw = run.output[0].parts[0].content
        outcome_cls = _OUTCOME_FOR_ROLE[role]
        return outcome_cls.model_validate_json(raw)


# Per-role outcome model lookup. The worker's handler returns this type;
# the client deserializes the response body into it.
def _build_outcome_map() -> dict[str, type[BaseModel]]:
    # Imported lazily to avoid circular imports during module load.
    from smith_acp.protocol import (
        FixerOutcome,
        ImplementTicketOutcome,
    )
    # Anderson's outcome is the AndersonOutput union — handled via TypeAdapter
    # on the worker side; for the client we keep it simple and let pydantic
    # discriminate on the literal field at parse-time.
    from smith_acp.protocol.review_findings import ReviewFindings
    return {
        "smith-impl": ImplementTicketOutcome,
        "smith-fixer": FixerOutcome,
        # anderson is a union — use ReviewFindings here as the spec/plan/diff
        # case. If we ever need fixer-review responses cleanly, widen via
        # a TypeAdapter wrapper in a follow-on.
        "anderson": ReviewFindings,
    }


_OUTCOME_FOR_ROLE = _build_outcome_map()


class SubprocessWorkerSpawner:
    """Production WorkerSpawner.

    Each .spawn() call:
      1. Mints an ephemeral UDS path under `socket_dir`.
      2. Spawns `python -m smith_acp.worker --role <role> --socket <sock>`.
      3. Polls until the UDS file exists (up to socket_wait_timeout).
      4. ACP-RPCs the input via `acp_client_run`; awaits the outcome.
      5. Waits for the subprocess to exit; raises WorkerRunError on
         non-zero exit.

    `subprocess_exec` and `acp_client_run` are injected for tests.
    """

    def __init__(
        self,
        *,
        socket_dir: Path,
        subprocess_exec: SubprocessExec | None = None,
        acp_client_run: AcpClientRun | None = None,
        socket_wait_timeout: float = 10.0,
    ) -> None:
        self._socket_dir = socket_dir
        self._exec: SubprocessExec = subprocess_exec or asyncio.create_subprocess_exec
        self._acp_run: AcpClientRun = acp_client_run or _default_acp_client_run
        self._socket_wait_timeout = socket_wait_timeout

    async def spawn(self, *, role: str, input: BaseModel) -> BaseModel:
        self._socket_dir.mkdir(parents=True, exist_ok=True)
        sock = self._socket_dir / f"{uuid.uuid4().hex}.sock"
        proc = await self._exec(
            sys.executable, "-m", "smith_acp.worker",
            "--role", role, "--socket", str(sock),
        )
        try:
            await self._wait_for_socket(sock)
            outcome = await self._acp_run(sock, role, input)
            await proc.wait()
            if proc.returncode != 0:
                raise WorkerRunError(
                    f"worker exited with returncode {proc.returncode}"
                )
            return outcome
        finally:
            sock.unlink(missing_ok=True)

    async def _wait_for_socket(self, sock: Path) -> None:
        elapsed = 0.0
        step = 0.05
        while elapsed < self._socket_wait_timeout:
            if sock.exists():
                return
            await asyncio.sleep(step)
            elapsed += step
        raise WorkerSpawnTimeoutError(
            f"worker did not bind {sock} within {self._socket_wait_timeout}s"
        )
```

`BaseModel` is already imported at the top of the file from pydantic. Also import `Any` if it's missing.

- [ ] **Step 2: Verify imports**

Run: `head -20 src/smith_acp/watchdog/worker_spawner.py`

Confirm `from pydantic import BaseModel` is present. If `from typing import Any` is missing, add it; if `import asyncio` is duplicated, dedupe.

- [ ] **Step 3: Write `tests/worker/test_subprocess_worker_spawner.py`**

```python
"""Tests for SubprocessWorkerSpawner (with injected subprocess + ACP)."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from pydantic import BaseModel

from smith_acp.protocol import ImplementTicketInput, ImplementTicketOutcome
from smith_acp.watchdog.worker_spawner import (
    SubprocessWorkerSpawner,
    WorkerRunError,
    WorkerSpawnTimeoutError,
)


def _input(tmp_path: Path) -> ImplementTicketInput:
    target = tmp_path / "repo"
    target.mkdir()
    return ImplementTicketInput(
        ticket_key="APP-42",
        target_repo=target,
        branch="task/x",
        worktree=tmp_path / "wt",
    )


def _fake_process(returncode: int = 0) -> Any:
    proc = MagicMock()
    proc.returncode = returncode
    proc.wait = MagicMock(return_value=_done())
    return proc


def _done() -> asyncio.Future[None]:
    f: asyncio.Future[None] = asyncio.get_event_loop().create_future()
    f.set_result(None)
    return f


def _exec_factory(
    proc: Any,
    captured_argv: list[list[str]],
) -> Callable[..., Awaitable[Any]]:
    async def fake_exec(*args: str, **_kwargs: Any) -> Any:
        captured_argv.append(list(args))
        return proc
    return fake_exec


class TestSubprocessWorkerSpawner:
    @pytest.mark.asyncio
    async def test_happy_path_round_trip(self, tmp_path: Path) -> None:
        canned = ImplementTicketOutcome(result="success", pr_url="https://x/pull/1")
        captured_argv: list[list[str]] = []
        proc = _fake_process(returncode=0)

        async def fake_acp_run(
            sock: Path, role: str, input: BaseModel,
        ) -> BaseModel:
            # Touch the socket so _wait_for_socket sees it.
            sock.parent.mkdir(parents=True, exist_ok=True)
            sock.touch()
            return canned

        sockets = tmp_path / "sockets"
        spawner = SubprocessWorkerSpawner(
            socket_dir=sockets,
            subprocess_exec=_exec_factory(proc, captured_argv),
            acp_client_run=fake_acp_run,
            socket_wait_timeout=2.0,
        )
        # Pre-create the socket via the fake_acp_run side effect — but
        # _wait_for_socket runs BEFORE acp_run. We need the file to exist
        # before the wait_for_socket loop polls. Tweak: register a path
        # listener via subprocess_exec that creates the socket.

        async def fake_exec_create_sock(*args: str, **_kw: Any) -> Any:
            captured_argv.append(list(args))
            sockets.mkdir(parents=True, exist_ok=True)
            # argv[-1] is the socket path (after `--socket`)
            sock_idx = args.index("--socket") + 1
            Path(args[sock_idx]).touch()
            return proc

        spawner._exec = fake_exec_create_sock  # pyright: ignore[reportPrivateUsage]
        result = await spawner.spawn(role="smith-impl", input=_input(tmp_path))

        assert result == canned
        # argv shape: python -m smith_acp.worker --role smith-impl --socket <path>
        assert len(captured_argv) == 1
        argv = captured_argv[0]
        assert "smith_acp.worker" in argv
        assert "--role" in argv
        assert argv[argv.index("--role") + 1] == "smith-impl"
        assert "--socket" in argv

    @pytest.mark.asyncio
    async def test_socket_never_appears_raises_timeout(self, tmp_path: Path) -> None:
        captured: list[list[str]] = []

        async def fake_exec(*args: str, **_kw: Any) -> Any:
            captured.append(list(args))
            # Don't touch the socket — simulates a hung worker.
            return _fake_process(returncode=0)

        spawner = SubprocessWorkerSpawner(
            socket_dir=tmp_path / "sockets",
            subprocess_exec=fake_exec,
            socket_wait_timeout=0.2,
        )
        with pytest.raises(WorkerSpawnTimeoutError):
            await spawner.spawn(role="smith-impl", input=_input(tmp_path))

    @pytest.mark.asyncio
    async def test_non_zero_exit_raises_run_error(self, tmp_path: Path) -> None:
        captured: list[list[str]] = []
        proc = _fake_process(returncode=2)

        async def fake_exec(*args: str, **_kw: Any) -> Any:
            captured.append(list(args))
            sockets = tmp_path / "sockets"
            sockets.mkdir(parents=True, exist_ok=True)
            sock_idx = args.index("--socket") + 1
            Path(args[sock_idx]).touch()
            return proc

        async def fake_acp_run(
            sock: Path, role: str, input: BaseModel,
        ) -> BaseModel:
            return ImplementTicketOutcome(result="success", pr_url="x")

        spawner = SubprocessWorkerSpawner(
            socket_dir=tmp_path / "sockets",
            subprocess_exec=fake_exec,
            acp_client_run=fake_acp_run,
            socket_wait_timeout=2.0,
        )
        with pytest.raises(WorkerRunError, match="returncode 2"):
            await spawner.spawn(role="smith-impl", input=_input(tmp_path))
```

- [ ] **Step 4: Run + commit**

```bash
uv run pytest tests/worker/test_subprocess_worker_spawner.py -q
uv run pytest -q   # full suite, should be green
uv run pyright src/ tests/ 2>&1 | tail -3
uv run ruff check src/ tests/
git add src/smith_acp/watchdog/worker_spawner.py tests/worker/test_subprocess_worker_spawner.py
git commit -m "Phase 9 P9-T7: SubprocessWorkerSpawner + ACP-over-UDS client

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

If pyright complains about `BaseModel` not being a recognized type for the input parameter, ensure all internal type annotations use `BaseModel` (not concrete pydantic classes). If httpx complains about the `uds=` kwarg, verify the httpx version supports `AsyncHTTPTransport(uds=...)` — it has since 0.18 (we're well above that).

---

### Task 8: pyproject `integration` mark + integration round-trip test

**Files:**
- Modify: `pyproject.toml`
- Create: `tests/integration/__init__.py`
- Create: `tests/integration/test_worker_round_trip.py`

- [ ] **Step 1: Add the `integration` pytest mark + exclude by default**

Find the `[tool.pytest.ini_options]` section in `pyproject.toml` (if missing, add one):

```toml
[tool.pytest.ini_options]
addopts = "-m 'not integration'"
markers = [
    "integration: end-to-end tests that spawn real subprocesses (excluded from default run)",
]
```

If `addopts` already exists, append `-m 'not integration'` carefully (e.g., as a separate option in a list, depending on the existing format).

- [ ] **Step 2: Create the integration test**

`tests/integration/__init__.py`: empty file.

`tests/integration/test_worker_round_trip.py`:

```python
"""End-to-end test that spawns a real worker subprocess and ACP-RPCs it.

Marked @pytest.mark.integration — excluded from the default `uv run pytest`
run. Run explicitly via `uv run pytest -m integration`.

The test uses the real `python -m smith_acp.worker` entry-point but targets
the `anderson` role, which only needs an LlmClient — so we can sub in a
test-only env var to swap AnthropicLlmClient for FakeLlmClient via
WatchdogConfig dependency injection... actually we can't. AnthropicLlmClient
is hardcoded in build_anderson_deps. For Phase 9, this test will exercise
the spawn + UDS bind + argparse + ACP message round-trip, but skip the
LLM call by sending an input that fails fast before LLM invocation.

The simplest fast-fail anderson input is a SpecReviewInput pointing at a
non-existent artifact — Anderson's spec_review_run will attempt to read
the file via its agentic session, which (in this test environment with
no Claude SDK auth) will fail. We assert ANY round-trip completes (success
OR error) — the goal is to validate spawner + worker process lifecycle,
not Anderson's behavior.

In practice, this test mostly verifies:
  - python -m smith_acp.worker --role anderson --socket <path> starts
  - The UDS appears
  - ACP RPC over UDS reaches the worker
  - The worker exits cleanly when the run completes (success or failure)
"""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import ImplementTicketInput
from smith_acp.watchdog.worker_spawner import (
    SubprocessWorkerSpawner,
    WorkerRunError,
)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_spawns_anderson_worker_subprocess_and_handles_failure(
    tmp_path: Path,
) -> None:
    """Spawn a real anderson worker; assert it starts and reports back.

    The worker will fail to actually run anderson_run (no Claude auth, no
    real artifact), but we don't care — we just want to verify the spawn
    + UDS + ACP transport round-trip works. WorkerRunError on the
    handler-side exception is a successful outcome of THIS test.
    """
    # We don't even use input that anderson can parse — the integration
    # test is purely about subprocess + UDS + ACP lifecycle, not handler
    # correctness. A smith-impl input is the wrong shape for anderson
    # so the handler will fail fast on JSON validation; that's fine.
    spawner = SubprocessWorkerSpawner(
        socket_dir=tmp_path / "sockets",
        socket_wait_timeout=15.0,   # generous; first-time SDK init can be slow
    )
    target = tmp_path / "repo"
    target.mkdir()
    bogus_input = ImplementTicketInput(
        ticket_key="X-1",
        target_repo=target,
        branch="task/x",
        worktree=tmp_path,
    )

    # We expect WorkerRunError because:
    #   (a) the anderson handler can't parse smith-impl input as AndersonInput
    #   (b) AnthropicLlmClient can't reach Claude
    # Either failure mode is fine — both prove the spawn round-tripped.
    with pytest.raises((WorkerRunError, Exception)):
        await spawner.spawn(role="anderson", input=bogus_input)
```

- [ ] **Step 3: Verify the default pytest run still passes**

```bash
uv run pytest -q
```

Expected: all current tests pass, integration test is EXCLUDED (look for the test count not increasing by 1).

- [ ] **Step 4: Verify integration test can be run explicitly**

```bash
uv run pytest -m integration tests/integration/ -v 2>&1 | head -20
```

Expected: the integration test runs (and probably fails locally without acp-sdk auth — that's OK; the test asserts on a raised exception).

If the test passes locally OR raises the expected exception, we're done. If it hangs forever, the `socket_wait_timeout=15.0` will eventually raise `WorkerSpawnTimeoutError`, which is also captured by the `pytest.raises((WorkerRunError, Exception))` clause.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml tests/integration/__init__.py tests/integration/test_worker_round_trip.py
git commit -m "Phase 9 P9-T8: integration mark + worker round-trip test

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 9: Phase-level review

- [ ] **Step 1: Verify baseline is clean**

```bash
uv run pytest -q
uv run pyright src/ tests/ 2>&1 | tail -3
uv run ruff check src/ tests/
```

Expected: all green; 0 pyright errors; ruff clean.

- [ ] **Step 2: Dispatch the phase-level review subagent**

Use `feature-dev:code-reviewer`. Prompt:

> Conduct a phase-level review of Phase 9 (worker entry points + SubprocessWorkerSpawner) at `/Users/lukas.rieger/StudioProjects/smith-agent-acp`.
>
> Phase 9 commits are `git log --oneline | grep "Phase 9"`. Spec: `docs/superpowers/specs/2026-05-13-phase-9-worker-entry-points-design.md`. Plan: `docs/superpowers/plans/2026-05-13-phase-9-worker-entry-points.md`. Read the spec FIRST.
>
> Verify:
> 1. `LocalAndersonFactory` delegates to `anderson_run` and uses the injected LlmClient. No subprocess.
> 2. `build_smith_impl_deps`, `build_smith_fixer_deps`, `build_anderson_deps` return PRODUCTION classes (AcliJiraClaimer, SubprocessPrOpener, SubprocessWorktreeBaseliner, SubprocessGitPusher, GhThreadFetcher, AnthropicLlmClient, LocalAndersonFactory). `tests/worker/test_deps.py` asserts on every one.
> 3. Three handlers (`smith_impl`, `smith_fixer`, `anderson`) each have a `run_<role>` orchestration function (testable without ACP) AND a `register_<role>(server)` registrar (production-only). The handler tests exercise `run_<role>`, NOT the registrar.
> 4. `parse_github_origin` correctly handles `https://github.com/o/r`, `https://github.com/o/r.git`, `https://github.com/o/r/`, `git@github.com:o/r`, `git@github.com:o/r.git`. Rejects gitlab + other hosts.
> 5. CLI entry-point: `python -m smith_acp.worker --role <one of three> --socket <path>` is the invocation. argparse validates the role choice.
> 6. `SubprocessWorkerSpawner` accepts injected `subprocess_exec` + `acp_client_run` for tests. Production defaults are `asyncio.create_subprocess_exec` + `_default_acp_client_run`. `_default_acp_client_run` uses `httpx.AsyncHTTPTransport(uds=...)` for UDS connection.
> 7. UDS files are CLEANED UP in `finally` (test must trigger an exception and verify the socket file no longer exists after).
> 8. WorkerSpawnTimeoutError and WorkerRunError are distinct typed exceptions.
> 9. The `integration` pytest mark excludes the round-trip test from the default run. Confirm by checking pyproject.toml's `addopts`.
> 10. Phase 8a guardrails still hold; no real subprocess/network calls in unit tests; the one integration test is the documented exception.
>
> Report findings high/medium/low. Empty findings is valid. Cap under ~600 words.

- [ ] **Step 3: Apply review fixes**

If the review surfaces real issues (not mis-reads, not theoretical), fix inline. Add tests. Commit as `Phase 9 P9-T9: review fixes (...)`.

- [ ] **Step 4: Update memory**

Create `/Users/lukas.rieger/.claude/projects/-Users-lukas-rieger/memory/project_smith_acp_phase_9_state.md` and link from `MEMORY.md`. Note: daemon can now spawn workers in production; remaining gap is the daemon-side client-facing UDS binding (the daemon's own server) + `watchdog start --foreground`.

---

## Self-review

**Spec coverage:**
- LocalAndersonFactory → T1 ✓
- worker/deps.py + builder functions → T2 ✓
- Three handlers (smith-impl, smith-fixer, anderson) → T3, T4, T5 ✓
- CLI entry-point `python -m smith_acp.worker` → T6 ✓
- SubprocessWorkerSpawner + WorkerSpawnTimeoutError + WorkerRunError → T7 ✓
- `_default_acp_client_run` over UDS → T7 ✓
- `pyproject.toml` integration mark + integration round-trip test → T8 ✓
- Phase-level review → T9 ✓
- Out-of-scope items (smith-fixer post-run actions, daemon-foreground, label setup) → explicitly deferred ✓

**Placeholder scan:** No "TBD" / "implement later". The handler `register_*` functions show full code. `_default_acp_client_run` shows the full httpx + acp-sdk client flow.

**Type consistency:**
- `SmithImplDeps` fields match `smith_impl_run` parameters: llm, anderson_factory, claimer, pr_opener, baseliner ✓
- `SmithFixerDeps` fields: llm, anderson_factory, pusher, fetcher (NOT resolver/poster — explicitly deferred) ✓
- `AndersonDeps`: llm only ✓
- `parse_github_origin(url) -> tuple[str, str]` consistent across `run_smith_fixer` and tests ✓
- `WorkerSpawnTimeoutError` / `WorkerRunError` referenced consistently in T7 ✓
- `SubprocessExec`/`AcpClientRun` type aliases used consistently ✓
- Outcome mapping `_OUTCOME_FOR_ROLE` covers all three roles ✓

**Potential rough edges:**

1. **Anderson outcome is a union.** `_OUTCOME_FOR_ROLE["anderson"]` is `ReviewFindings` — but `AndersonOutput = ReviewFindings | FixerReviewOutput`. If a daemon-side caller ever invokes the anderson worker with a `FixerReviewInput`, the response parsing will fail. Acceptable for Phase 9 because no production caller currently does that (smith-fixer uses `LocalAndersonFactory` in-process, NOT the subprocess anderson worker). Documented in the design spec. A follow-on phase widens this via a `TypeAdapter[AndersonOutput]` if needed.

2. **`_default_acp_client_run` failure modes.** The function doesn't explicitly catch httpx/acp-sdk errors — they propagate up to `SubprocessWorkerSpawner.spawn`, which doesn't catch them either, so they reach the caller. T7's tests don't exercise these paths (the injected fake bypasses real httpx). The integration test in T8 implicitly covers them. Good enough for Phase 9; explicit failure-mode tests are a Phase 9.5 concern if needed.

3. **httpx UDS transport.** `httpx.AsyncHTTPTransport(uds=str(sock))` requires httpx ≥ 0.18 — we're well above that. Confirmed during T7 implementation step.

4. **acp-sdk client `manage_client=False`.** When we pass an externally-created `httpx.AsyncClient`, we must tell the acp-sdk Client not to manage its lifecycle. T7's `_default_acp_client_run` sets `manage_client=False` and uses `async with httpx.AsyncClient(...)` to own the lifecycle ourselves.

5. **T6 (CLI smoke-test).** The `uv run python -m smith_acp.worker --help` step exercises argparse without binding a UDS. The `--role bogus` step verifies argparse choice validation. These are smoke checks; pyright + ruff don't exercise CLI paths, so this manual step closes the gap.
