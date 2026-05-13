# Phase 9 — Worker Entry Points + SubprocessWorkerSpawner (design spec)

**Status:** approved 2026-05-13
**Predecessor:** Phase 8c (smith-impl production wiring), Phase 5.5, Phase 4.5
**Successor (likely):** daemon-side client wiring (`smith watchdog start --foreground`), label-management on stuck/error paths, end-to-end smoke

## Goal

Make the daemon able to actually spawn workers in production. Three pieces:

1. **Worker entry-point CLI** — `python -m smith_acp.worker --role <name> --socket <path>` starts an acp-sdk `Server` bound to the UDS, registers ONE agent handler for the role, and serves the request.
2. **Per-role handlers** — three thin functions that wire the production deps and call `smith_impl_run` / `smith_fixer_run` / `anderson_run`.
3. **Production `SubprocessWorkerSpawner`** — implements the existing `WorkerSpawner` Protocol via `asyncio.create_subprocess_exec` + ACP-over-UDS round-trip.

After Phase 9, given a running daemon (deferred), the full pipeline can execute end-to-end against real `acli` / `gh` / `git`. The daemon's own ACP-server-side binding and `watchdog start --foreground` remain deferred.

## Architectural principles

1. **Subprocess-per-run lifecycle.** Each worker process binds one UDS, serves ONE ACP run, exits. Matches the existing `WorkerSpawner.spawn(...)` shape (one input → one outcome).

2. **In-process Anderson.** `LocalAndersonFactory` inside the smith-impl/fixer worker calls `anderson_run(input, llm)` directly — no recursive subprocess spawn. Simpler; one less UDS per Smith run; Anderson still gets full Claude Code tool access via the same `LlmClient`.

3. **Config-driven dep construction.** Each worker reads `WatchdogConfig` from `<target_repo>/.smith/config.json` (the same file the daemon reads). Production class injection — `AcliJiraClaimer`, `SubprocessPrOpener`, `SubprocessWorktreeBaseliner`, `SubprocessGitPusher`, `GhThreadFetcher`, `GhThreadResolver`, `GhSummaryCommentPoster`, `AnthropicLlmClient`, `LocalAndersonFactory` — happens in three free functions in `worker/deps.py`.

4. **No fakes leak into production.** A dedicated unit test asserts that `build_<role>_deps(config)` returns `isinstance(deps.X, <ProductionClass>)` for every Protocol-typed field. Catches accidental regression.

5. **No retry at the spawner layer.** The dispatcher already has cancellation + round-cap policies above. Spawner failures bubble as typed exceptions.

## What's in Phase 9

**New code:**
- `src/smith_acp/worker/__main__.py` — CLI entry; argparse `--role` + `--socket`; constructs acp-sdk `Server`, registers the role's handler, calls `await server.serve(uds=<socket>, self_registration=False)`.
- `src/smith_acp/worker/handlers/smith_impl.py` — handler wrapping `smith_impl_run`.
- `src/smith_acp/worker/handlers/smith_fixer.py` — handler wrapping `smith_fixer_run`.
- `src/smith_acp/worker/handlers/anderson.py` — handler wrapping `anderson_run`.
- `src/smith_acp/worker/deps.py` — `SmithImplDeps`, `SmithFixerDeps`, `AndersonDeps` pydantic models + `build_smith_impl_deps`, `build_smith_fixer_deps`, `build_anderson_deps` free functions.
- `src/smith_acp/worker/local_anderson_factory.py` — `LocalAndersonFactory` in-process production AndersonFactory.
- `src/smith_acp/watchdog/worker_spawner.py` — add `SubprocessWorkerSpawner`, `WorkerSpawnTimeoutError`, `WorkerRunError`.

**Test code:**
- `tests/worker/handlers/test_smith_impl_handler.py`
- `tests/worker/handlers/test_smith_fixer_handler.py`
- `tests/worker/handlers/test_anderson_handler.py`
- `tests/worker/test_deps.py` (production-deps construction tests — no fake leaks)
- `tests/worker/test_local_anderson_factory.py`
- `tests/worker/test_subprocess_worker_spawner.py` (injects fake subprocess + fake ACP-client)
- `tests/integration/test_worker_round_trip.py` (marked `@pytest.mark.integration`, excluded by default; spawns a real worker subprocess)

**Modify:**
- `pyproject.toml` — register the `integration` pytest mark; default `addopts` excludes it (`-m "not integration"`).

**Out of scope (deferred):**
- Daemon-side ACP UDS binding (the daemon's `WatchdogServer.serve(uds=...)` invocation).
- `smith watchdog start --foreground` actually running the daemon loop.
- `auto-impl-failed` JIRA label management on stuck/error outcomes.
- `gh label create` idempotent setup of GitHub labels (`smith-authored`, `needs-human-attention`).
- A full end-to-end smoke test that uses real `acli`/`gh`/`git` against a sandbox repo.
- Post-run thread resolution + summary comment posting after `smith_fixer_run`. These need per-thread validation data that `FixerOutcome` doesn't expose today; widening `FixerOutcome` (or returning the full `FixerReviewOutput` from `smith_fixer_run`) is a Phase 4.5 follow-on.

## Worker entry-point shape

```python
# src/smith_acp/worker/__main__.py
import argparse
import asyncio

from acp_sdk.server import Server

from smith_acp.worker.handlers.smith_impl import register_smith_impl
from smith_acp.worker.handlers.smith_fixer import register_smith_fixer
from smith_acp.worker.handlers.anderson import register_anderson


_REGISTRARS = {
    "smith-impl": register_smith_impl,
    "smith-fixer": register_smith_fixer,
    "anderson": register_anderson,
}


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", required=True, choices=list(_REGISTRARS))
    parser.add_argument("--socket", required=True)
    args = parser.parse_args()

    server = Server()
    _REGISTRARS[args.role](server)
    await server.serve(uds=args.socket, self_registration=False)


if __name__ == "__main__":
    asyncio.run(main())
```

Each `register_<role>(server)` decorates its handler with `@server.agent(name="<role>")`. The handler reads typed input via acp-sdk's machinery (acp-sdk handles JSON ↔ pydantic conversion).

## Per-role handler shape

```python
# src/smith_acp/worker/handlers/smith_impl.py
from acp_sdk.server import Server

from smith_acp.protocol import ImplementTicketInput, ImplementTicketOutcome
from smith_acp.services.smith_impl.run import smith_impl_run
from smith_acp.state import StateStore
from smith_acp.worker.deps import build_smith_impl_deps


def register_smith_impl(server: Server) -> None:
    @server.agent(name="smith-impl")
    async def handler(input: ImplementTicketInput) -> ImplementTicketOutcome:
        config = StateStore(input.target_repo).load_config()
        deps = build_smith_impl_deps(config)
        return await smith_impl_run(
            input=input,
            llm=deps.llm,
            anderson_factory=deps.anderson_factory,
            claimer=deps.claimer,
            pr_opener=deps.pr_opener,
            baseliner=deps.baseliner,
        )
```

`StateStore(input.target_repo).load_config()` is how the daemon already reads `WatchdogConfig`. The worker uses the same code path.

### Smith-fixer handler responsibilities

The smith-fixer handler fetches threads first, then delegates to `smith_fixer_run`. Post-run actions (resolve threads, post summary comment) are NOT in Phase 9 — they require a Phase 4.5 follow-on to widen the worker's return data.

```python
async def handler(input: FixPrRoundInput) -> FixerOutcome:
    config = StateStore(input.target_repo).load_config()
    deps = build_smith_fixer_deps(config)

    owner, repo = _parse_origin_remote(input.worktree)
    threads = await deps.fetcher.fetch(
        owner=owner, repo=repo, pr_number=input.pr_number,
    )
    return await smith_fixer_run(
        input=input, llm=deps.llm, threads=threads,
        anderson_factory=deps.anderson_factory, pusher=deps.pusher,
    )
```

`_parse_origin_remote(worktree)` runs `git remote get-url origin` and parses `owner/repo` from the URL (matches `https://github.com/<owner>/<repo>.git` and `git@github.com:<owner>/<repo>.git`). Defined in `worker/handlers/smith_fixer.py` as a private helper. Raises if origin is not a GitHub URL.

## `worker/deps.py` shape

Three pydantic models (frozen, extra=forbid) + three builder functions:

```python
class SmithImplDeps(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)
    llm: LlmClient
    anderson_factory: AndersonFactory
    claimer: JiraClaimer
    pr_opener: PrOpener
    baseliner: WorktreeBaseliner


def build_smith_impl_deps(config: WatchdogConfig) -> SmithImplDeps:
    llm = AnthropicLlmClient()
    return SmithImplDeps(
        llm=llm,
        anderson_factory=LocalAndersonFactory(llm=llm),
        claimer=AcliJiraClaimer(target_status=config.jira_claim_status),
        pr_opener=SubprocessPrOpener(),
        baseliner=SubprocessWorktreeBaseliner(),
    )


class SmithFixerDeps(BaseModel):
    """All production deps the smith-fixer handler needs.

    The handler uses fetcher to get the threads, then calls
    smith_fixer_run. ThreadResolver and SummaryCommentPoster are
    INTENTIONALLY OMITTED — the post-run actions (resolve threads,
    post summary comment) need per-thread validation data that
    smith_fixer_run doesn't currently return. Adding that requires a
    Phase 4.5 follow-on (widen FixerOutcome or return the full
    FixerReviewOutput). Deferred to a later phase.
    """
    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)
    llm: LlmClient
    anderson_factory: AndersonFactory
    pusher: GitPusher
    fetcher: ThreadFetcher


def build_smith_fixer_deps(config: WatchdogConfig) -> SmithFixerDeps:
    del config   # smith_fixer doesn't need any WatchdogConfig fields today
    llm = AnthropicLlmClient()
    return SmithFixerDeps(
        llm=llm,
        anderson_factory=LocalAndersonFactory(llm=llm),
        pusher=SubprocessGitPusher(),
        fetcher=GhThreadFetcher(),
    )


class AndersonDeps(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)
    llm: LlmClient


def build_anderson_deps(config: WatchdogConfig) -> AndersonDeps:
    del config
    return AndersonDeps(llm=AnthropicLlmClient())
```

`arbitrary_types_allowed=True` is needed because Protocol-typed fields aren't pydantic-validatable. The fields are typed against the Protocols; runtime instances are concrete production classes.

## `LocalAndersonFactory` shape

```python
# src/smith_acp/worker/local_anderson_factory.py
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

## `SubprocessWorkerSpawner` shape

```python
# Additions to src/smith_acp/watchdog/worker_spawner.py

import asyncio
import sys
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path

from pydantic import BaseModel


class WorkerSpawnTimeoutError(RuntimeError):
    """Worker subprocess never bound the UDS within timeout."""


class WorkerRunError(RuntimeError):
    """Worker subprocess exited non-zero or returned a malformed outcome."""


_SubprocessExec = Callable[..., Awaitable[asyncio.subprocess.Process]]
_AcpClientRun = Callable[[Path, str, BaseModel], Awaitable[BaseModel]]


class SubprocessWorkerSpawner:
    """Production WorkerSpawner — spawns a Python subprocess per run.

    Each run: generate ephemeral UDS, spawn `python -m smith_acp.worker
    --role <role> --socket <sock>`, wait for the worker to bind, ACP-RPC
    the input, await the outcome, wait for process exit, clean up.

    The _subprocess_exec and _acp_client_run callables are injected so
    tests can stub the subprocess + ACP transport without mocking
    asyncio internals.
    """

    def __init__(
        self,
        *,
        socket_dir: Path,
        subprocess_exec: _SubprocessExec | None = None,
        acp_client_run: _AcpClientRun | None = None,
        socket_wait_timeout: float = 10.0,
    ) -> None:
        self._socket_dir = socket_dir
        self._exec = subprocess_exec or asyncio.create_subprocess_exec
        self._acp_run = acp_client_run or _default_acp_client_run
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


async def _default_acp_client_run(
    sock: Path, role: str, input: BaseModel,
) -> BaseModel:
    """Send the input via acp-sdk client over UDS; return parsed outcome."""
    # Implemented during T6 — uses acp_sdk.client.Client connected to UDS.
    # Details depend on the acp-sdk client surface; if the public client
    # API doesn't support UDS, fall back to httpx with a UDS-aware
    # transport (httpx.AsyncHTTPTransport(uds=...)).
    ...   # spec placeholder; concrete impl in T6
```

`_default_acp_client_run` is the spec-level seam where ACP-over-UDS RPC happens. The exact code depends on the acp-sdk client surface. The plan will explore this during T6.

## Error handling summary

| Failure | Behavior |
|---|---|
| Worker subprocess fails to launch | `asyncio.create_subprocess_exec` raises `OSError`/`FileNotFoundError` → bubbles to the Dispatcher |
| UDS never appears in `socket_wait_timeout` | `WorkerSpawnTimeoutError` raised; worker process killed (TODO: explicit kill in `finally`) |
| ACP RPC fails (worker crashed mid-run, or invalid response) | `WorkerRunError` raised; subprocess return code surfaced |
| Handler raises uncaught exception | acp-sdk Server returns `RunFailedEvent`; client translates to `WorkerRunError` with the error message |
| Worker emits valid outcome but wrong pydantic shape | `pydantic.ValidationError` propagates |

`SubprocessWorkerSpawner.spawn(...)` does not retry. The dispatcher's existing policy handles retry-vs-escalate decisions one level up.

## Testing strategy

**Per-handler tests** (one file per role):
- Inject a fake `WatchdogConfig` and patch `build_<role>_deps` to return a fake-deps bag.
- Verify the handler delegates to the right `run.py` function with the right args.
- Verify the typed outcome flows through unchanged.

**`worker/test_deps.py`** (production-deps construction):
- For each role: call `build_<role>_deps(config)` with a representative `WatchdogConfig`.
- Assert `isinstance(deps.X, <ProductionClass>)` for every field.
- Catches future regressions where someone accidentally swaps in a `Fake*` class.

**`worker/test_local_anderson_factory.py`:**
- Inject a `FakeLlmClient`; verify `LocalAndersonFactory.invoke(SpecReviewInput(...))` calls `anderson_run` (and through it, the LLM).

**`worker/test_subprocess_worker_spawner.py`:**
- Inject fake `subprocess_exec` (returns a mock Process whose `.wait()` resolves and `.returncode` is 0) and fake `acp_client_run` (returns a canned outcome).
- Verify: (a) UDS path uses `socket_dir`, (b) `python -m smith_acp.worker --role X --socket Y` is the spawned argv, (c) socket-wait polls correctly when the file appears, (d) timeout raises `WorkerSpawnTimeoutError`, (e) non-zero process exit raises `WorkerRunError`.

**`tests/integration/test_worker_round_trip.py`** (`@pytest.mark.integration`, excluded from default `pytest`):
- Spawns a real `python -m smith_acp.worker --role anderson --socket <tmp>` against a stub handler module (test-only) whose dependency builder returns fakes.
- Round-trips a `SpecReviewInput`, asserts the returned `ReviewFindings` matches.
- Tests the SPAWNER ↔ WORKER ENTRY-POINT process lifecycle, not the production deps.
- Run locally; not in standard CI cadence.

**Phase 8a guardrails hold** — pytest-socket + pytest-subprocess + argv-denylist still block any leaked real subprocess outside integration scope.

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
- `src/smith_acp/watchdog/worker_spawner.py` — add `SubprocessWorkerSpawner`, `WorkerSpawnTimeoutError`, `WorkerRunError`, plus the `_default_acp_client_run` helper.
- `pyproject.toml` — register the `integration` pytest mark; default `addopts` `-m "not integration"`.

**Delete:** none.

## Open questions resolved during design

- **`acp_sdk.client.Client` API for UDS:** if the public client doesn't support UDS, fall back to `httpx.AsyncClient` with `httpx.AsyncHTTPTransport(uds=<sock>)`. Decided during T6 implementation.
- **`build_<role>_deps`: free function vs. class:** chose free functions. Simpler; easier to test; matches existing Phase 8b/8c builders (`SubprocessGitPusher` etc.) which are also constructed freely at call sites.
- **Per-run vs. long-running worker process:** chose per-run. Matches the existing `WorkerSpawner` contract (one spawn → one outcome).

## Self-review

**Spec coverage.** Every spec section maps to a task in the implementation plan: worker entry-point (T1), three handlers (T2–T4), `worker/deps.py` (T5), `LocalAndersonFactory` (T6 — but really independent; could be T1.5), `SubprocessWorkerSpawner` (T6/T7), integration test (T8), phase-level review (T9).

**Agent freedom preserved.** No new system prompt; no new tool/plugin restrictions; `LocalAndersonFactory` invokes `anderson_run` which uses the same `run_agentic_session` machinery as before.

**Drift-proof contract.** Round caps, outcome enums, gate sequencing — all unchanged from Phase 5.5/8c. Phase 9 adds transport, not orchestration.

**Test isolation.** All standard tests use Fake* implementations. The single integration test is marked + excluded by default. Phase 8a guardrails are the backstop.

**Daemon readiness after 9.** The daemon's `Dispatcher` can be wired with `SubprocessWorkerSpawner(socket_dir=cfg.target_repo / ".smith/sockets")` instead of `FakeWorkerSpawner`. Once the daemon's own client-facing UDS binds (deferred), the full pipeline runs.

**Single point of fake-leak detection.** `tests/worker/test_deps.py` asserts on production-class types. Adding a new Protocol/production-class pair in a future phase only requires adding one isinstance check; the existing tests fail-loudly if the production builder regresses.
