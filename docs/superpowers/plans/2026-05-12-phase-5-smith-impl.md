# Phase 5 — smith-impl Worker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Implement the `smith_impl_run` worker — the smith-impl ACP entry point. It orchestrates one ticket end-to-end through four typed gates (claim → enrich → spec → plan → impl → PR), with Anderson reviewing each artifact via Python-side loops.

**Architecture:** Single async `smith_impl_run(input, llm, skill_runner, anderson_factory, claimer, pr_opener) -> ImplementTicketOutcome` entry. Each phase of the pipeline is a small typed function that calls one superpowers skill via the injected SkillRunner Protocol, then loops at most 3 rounds against an injected AndersonFactory. Production wiring (real JIRA, real PR open) lives behind Protocol stubs; Phase 5 ships orchestration only.

**No external services in tests** — every dependency (LlmClient, SkillRunner, AndersonFactory, JiraClaimer, PrOpener) is Protocol-injected. Tests use `FakeLlmClient` / `FakeSkillRunner` / `FakeAndersonFactory` / `FakeJiraClaimer` / `FakePrOpener`. No real Anthropic API, no real `gh`, no real JIRA, no real subprocess git push.

---

## What's in Phase 5 vs deferred to Phase 5.x

**In Phase 5 (this plan):**
- `SkillRunner` Protocol (`smith_acp.shared.skill_runner`) + thin extraction of FakeSkillRunner's contract — the existing `FakeSkillRunner` already implements this surface; the production AnthropicLlmClient delegates to it.
- `AndersonFactory` Protocol — reused from smith-fixer. Phase 5 introduces a shared location (`smith_acp.shared.anderson_factory`) so smith-impl and smith-fixer don't define separate Protocols. (Refactor: move from `smith_acp.services.smith_fixer.anderson_factory` to `smith_acp.shared.anderson_factory`, re-export from old path for backwards compat? No — there's no production yet. Just move it.) Verify with the existing smith-fixer tests after refactor.
- `JiraClaimer` Protocol + `FakeJiraClaimer` — abstracts "transition JIRA ticket + add `smith-claimed` label".
- `PrOpener` Protocol + `FakePrOpener` — abstracts "open the PR, return its URL".
- `gate_with_anderson_loop` — pure async helper. Given a per-round revise callback and an Anderson factory invocation, runs ≤3 rounds; converges when no high-severity findings remain; raises `GateStuckError` if still high-sev at round 3.
- `claim` step — invokes injected `JiraClaimer`.
- `enrich` step — writes a brief.md file via a single LLM call. Pure code, no skill needed.
- `gate_spec` — invokes `superpowers:brainstorming` skill, then runs Anderson spec-mode loop.
- `gate_plan` — invokes `superpowers:writing-plans` skill, then runs Anderson plan-mode loop.
- `gate_impl` — invokes `superpowers:subagent-driven-development` skill, then runs Anderson diff-mode loop. Uses the input's `git_range` derived from the worktree's baseline commit (mocked via a `WorktreeBaseliner` Protocol).
- `open_pr` step — invokes injected `PrOpener`; returns PR URL.
- Top-level `smith_impl_run` orchestrator stitching the above.
- Integration test exercising the whole pipeline against all Fake doubles.

**Deferred to Phase 5.x** (Protocol-injected so contracts are typed):
- `JiraClaimer` production impl (gh JIRA bridge or REST).
- `PrOpener` production impl (`gh pr create`).
- `WorktreeBaseliner` production impl (real `git rev-parse`).
- Revise-artifact LLM helper that takes findings + current artifact and rewrites — Phase 5 stubs this behind `ReviseArtifactFn` Protocol; production wires to a real LLM call in Phase 5.x.
- `SkillRunner` production impl (claude-agent-sdk plugin loader). Phase 5 wires `FakeSkillRunner` everywhere.

The Phase 5 deliverable is the *typed orchestrator* — production wiring of these Protocols is mechanical.

---

## File structure

| File | Responsibility |
|---|---|
| `src/smith_acp/shared/skill_runner.py` | `SkillRunner` Protocol (re-export FakeSkillRunner as a usable test double via existing class) |
| `src/smith_acp/shared/anderson_factory.py` | `AndersonFactory` Protocol + `FakeAndersonFactory` (moved from smith_fixer) |
| `src/smith_acp/services/smith_impl/__init__.py` | Package marker |
| `src/smith_acp/services/smith_impl/jira_claimer.py` | `JiraClaimer` Protocol + `FakeJiraClaimer` |
| `src/smith_acp/services/smith_impl/pr_opener.py` | `PrOpener` Protocol + `PrOpenOutcome` + `FakePrOpener` |
| `src/smith_acp/services/smith_impl/worktree_baseliner.py` | `WorktreeBaseliner` Protocol + `FakeWorktreeBaseliner` |
| `src/smith_acp/services/smith_impl/revise_artifact.py` | `ReviseArtifactFn` Protocol + `FakeReviseArtifact` |
| `src/smith_acp/services/smith_impl/gate_stuck_error.py` | `GateStuckError` exception |
| `src/smith_acp/services/smith_impl/anderson_loop.py` | `gate_with_anderson_loop` pure helper |
| `src/smith_acp/services/smith_impl/claim.py` | `claim_ticket` function |
| `src/smith_acp/services/smith_impl/enrich.py` | `enrich_brief` function (writes brief.md) |
| `src/smith_acp/services/smith_impl/spec_gate.py` | `gate_spec` |
| `src/smith_acp/services/smith_impl/plan_gate.py` | `gate_plan` |
| `src/smith_acp/services/smith_impl/impl_gate.py` | `gate_impl` |
| `src/smith_acp/services/smith_impl/open_pr.py` | `open_pr` |
| `src/smith_acp/services/smith_impl/run.py` | `smith_impl_run` top-level orchestrator |

Plus tests under `tests/services/smith_impl/` and `tests/shared/` for the moved AndersonFactory.

---

### Task 1: Move AndersonFactory to shared

`smith-impl` and `smith-fixer` both depend on `AndersonFactory`. Rather than have one service import from the other (smith-impl from smith-fixer would be a bad layering — smith-fixer is a peer worker, not a shared utility), move the Protocol + Fake to `smith_acp.shared`.

- [ ] **Files**:
  - Create: `src/smith_acp/shared/anderson_factory.py`
  - Delete: `src/smith_acp/services/smith_fixer/anderson_factory.py`
  - Modify: `src/smith_acp/services/smith_fixer/run.py` (update import)
  - Modify: `tests/services/smith_fixer/test_anderson_factory.py` → move to `tests/shared/test_anderson_factory.py` (paths updated, asserts unchanged)
  - Modify: `tests/services/smith_fixer/test_run.py` (update import)
  - Modify: `src/smith_acp/shared/__init__.py` to re-export `AndersonFactory` and `FakeAndersonFactory`

- [ ] **Step 1 — RED**: Run `uv run pytest tests/services/smith_fixer/ -q` to confirm 14 tests currently pass against the smith_fixer location. (Sanity baseline.)

- [ ] **Step 2 — Move source**:
  Copy `src/smith_acp/services/smith_fixer/anderson_factory.py` to `src/smith_acp/shared/anderson_factory.py` (content unchanged — same Protocol + Fake + `_RecordedCall`).

- [ ] **Step 3 — Delete old source**:
  Delete `src/smith_acp/services/smith_fixer/anderson_factory.py`.

- [ ] **Step 4 — Update consumer**:
  In `src/smith_acp/services/smith_fixer/run.py`, change:
  ```python
  from smith_acp.services.smith_fixer.anderson_factory import AndersonFactory
  ```
  to:
  ```python
  from smith_acp.shared.anderson_factory import AndersonFactory
  ```

- [ ] **Step 5 — Move test**:
  Move `tests/services/smith_fixer/test_anderson_factory.py` to `tests/shared/test_anderson_factory.py`. Update the import inside from `smith_acp.services.smith_fixer.anderson_factory` to `smith_acp.shared.anderson_factory`. Create `tests/shared/__init__.py` (empty) if it doesn't exist.

- [ ] **Step 6 — Update test consumer**:
  In `tests/services/smith_fixer/test_run.py`, change:
  ```python
  from smith_acp.services.smith_fixer.anderson_factory import FakeAndersonFactory
  ```
  to:
  ```python
  from smith_acp.shared.anderson_factory import FakeAndersonFactory
  ```

- [ ] **Step 7 — Re-export from shared package**:
  Modify `src/smith_acp/shared/__init__.py` to also include:
  ```python
  from smith_acp.shared.anderson_factory import AndersonFactory, FakeAndersonFactory
  ```
  and add both to `__all__`.

- [ ] **Step 8 — Verify**: Run `uv run pytest -q`, `uv run pyright src/ tests/`, `uv run ruff check src/ tests/`. All clean (214 tests still pass).

- [ ] **Step 9 — Commit**:
  ```bash
  git add src/smith_acp/shared/anderson_factory.py \
          src/smith_acp/shared/__init__.py \
          src/smith_acp/services/smith_fixer/run.py \
          tests/services/smith_fixer/test_run.py \
          tests/shared/test_anderson_factory.py \
          tests/shared/__init__.py
  git rm src/smith_acp/services/smith_fixer/anderson_factory.py
  git rm tests/services/smith_fixer/test_anderson_factory.py
  git commit -m "$(cat <<'EOF'
  Phase 5 P5-T1: move AndersonFactory from smith_fixer to shared

  Smith-impl and smith-fixer both depend on AndersonFactory; rather than
  one worker importing from the other (bad layering), the Protocol and
  Fake move to smith_acp.shared. Re-exported from smith_acp.shared for
  convenience.

  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
  EOF
  )"
  ```

---

### Task 2: SkillRunner Protocol

Smith-impl invokes superpowers skills (brainstorming, writing-plans, subagent-driven-development) and gets back artifact paths. Production wraps claude-agent-sdk's plugin loader; tests use `FakeSkillRunner`. Define the Protocol explicitly.

- [ ] **Files**:
  - Create: `src/smith_acp/shared/skill_runner.py`
  - Modify: `src/smith_acp/shared/__init__.py` to re-export `SkillRunner`
  - Create: `tests/shared/test_skill_runner.py`

- [ ] **Test**:
```python
"""Tests for SkillRunner Protocol — FakeSkillRunner already implements it."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.shared import FakeSkillRunner, SkillRunner


class TestSkillRunnerProtocol:
    def test_fake_implements_protocol(self) -> None:
        r: SkillRunner = FakeSkillRunner(script=[])
        assert r is not None

    @pytest.mark.asyncio
    async def test_fake_returns_canned_artifact(self, tmp_path: Path) -> None:
        artifact = tmp_path / "out.md"
        artifact.write_text("# hello")
        runner = FakeSkillRunner(script=[("superpowers:brainstorming", artifact)])
        result = await runner.invoke_skill(
            name="superpowers:brainstorming",
            input={"brief": "x"},
        )
        assert result == artifact
        assert result.read_text() == "# hello"
```

- [ ] **Source** (`src/smith_acp/shared/skill_runner.py`):
```python
"""SkillRunner — invokes a superpowers skill, returns the artifact path.

Production: wraps claude-agent-sdk's plugin loader to delegate writing/doing
work to a packaged superpowers skill, then returns the path the skill wrote.
Tests use FakeSkillRunner with pre-scripted (skill_name, artifact_path) pairs.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol


class SkillRunner(Protocol):
    """Invoke a named superpowers skill and return the artifact path it produced."""

    async def invoke_skill(self, *, name: str, input: dict[str, Any]) -> Path: ...
```

- [ ] **Re-export**: in `src/smith_acp/shared/__init__.py`, add `SkillRunner` to the imports and `__all__`.

- [ ] **Verify + commit** with subject "Phase 5 P5-T2: SkillRunner Protocol".

---

### Task 3: JiraClaimer Protocol + FakeJiraClaimer

- [ ] **Files**:
  - `src/smith_acp/services/smith_impl/__init__.py` (empty)
  - `src/smith_acp/services/smith_impl/jira_claimer.py`
  - `tests/services/smith_impl/__init__.py` (empty)
  - `tests/services/smith_impl/test_jira_claimer.py`

- [ ] **Test**:
```python
"""Tests for JiraClaimer + FakeJiraClaimer."""
from __future__ import annotations

import pytest

from smith_acp.services.smith_impl.jira_claimer import (
    ClaimOutcome,
    FakeJiraClaimer,
    JiraClaimer,
)


class TestFakeJiraClaimer:
    @pytest.mark.asyncio
    async def test_default_succeeds(self) -> None:
        claimer = FakeJiraClaimer()
        result = await claimer.claim(ticket_key="APP-1234")
        assert result.success is True
        assert claimer.calls == ["APP-1234"]

    @pytest.mark.asyncio
    async def test_fail_next(self) -> None:
        claimer = FakeJiraClaimer()
        claimer.fail_next("transition rejected")
        result = await claimer.claim(ticket_key="APP-1234")
        assert result.success is False
        assert result.error_message == "transition rejected"

    @pytest.mark.asyncio
    async def test_records_multiple_calls(self) -> None:
        claimer = FakeJiraClaimer()
        await claimer.claim(ticket_key="APP-1")
        await claimer.claim(ticket_key="APP-2")
        assert claimer.calls == ["APP-1", "APP-2"]

    def test_protocol_check(self) -> None:
        c: JiraClaimer = FakeJiraClaimer()
        assert c is not None
```

- [ ] **Source**:
```python
"""JiraClaimer — abstraction over JIRA claim (transition + add label).

Production (Phase 5.x): wraps the gh JIRA bridge or atlassian REST.
Tests inject FakeJiraClaimer.
"""
from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict


class ClaimOutcome(BaseModel):
    """Result of attempting to claim a JIRA ticket."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    success: bool
    error_message: str | None = None


class JiraClaimer(Protocol):
    async def claim(self, *, ticket_key: str) -> ClaimOutcome: ...


class FakeJiraClaimer:
    """Test double. Defaults to success; can be configured to fail next call."""

    def __init__(self) -> None:
        self._next_failure: str | None = None
        self.calls: list[str] = []

    def fail_next(self, error_message: str) -> None:
        self._next_failure = error_message

    async def claim(self, *, ticket_key: str) -> ClaimOutcome:
        self.calls.append(ticket_key)
        if self._next_failure is not None:
            msg = self._next_failure
            self._next_failure = None
            return ClaimOutcome(success=False, error_message=msg)
        return ClaimOutcome(success=True)
```

- [ ] **Verify + commit** with subject "Phase 5 P5-T3: JiraClaimer Protocol + FakeJiraClaimer".

---

### Task 4: PrOpener Protocol + FakePrOpener

- [ ] **Files**: `src/smith_acp/services/smith_impl/pr_opener.py`, `tests/services/smith_impl/test_pr_opener.py`

- [ ] **Test**:
```python
"""Tests for PrOpener + FakePrOpener."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.pr_opener import (
    FakePrOpener,
    PrOpenOutcome,
    PrOpener,
)


class TestFakePrOpener:
    @pytest.mark.asyncio
    async def test_default_returns_canned_url(self) -> None:
        opener = FakePrOpener()
        result = await opener.open(
            ticket_key="APP-1234",
            branch="task/foo",
            worktree=Path("/r"),
            spec_path=Path("/r/spec.md"),
            plan_path=Path("/r/plan.md"),
        )
        assert result.success is True
        assert result.pr_url is not None
        assert "github.com" in result.pr_url

    @pytest.mark.asyncio
    async def test_configurable_url(self) -> None:
        opener = FakePrOpener()
        opener.next_url("https://github.com/myorg/repo/pull/42")
        result = await opener.open(
            ticket_key="x", branch="b",
            worktree=Path("/r"), spec_path=Path("/x"), plan_path=Path("/y"),
        )
        assert result.pr_url == "https://github.com/myorg/repo/pull/42"

    @pytest.mark.asyncio
    async def test_fail_next(self) -> None:
        opener = FakePrOpener()
        opener.fail_next("no commits to push")
        result = await opener.open(
            ticket_key="x", branch="b",
            worktree=Path("/r"), spec_path=Path("/x"), plan_path=Path("/y"),
        )
        assert result.success is False
        assert result.pr_url is None
        assert result.error_message == "no commits to push"

    def test_protocol_check(self) -> None:
        o: PrOpener = FakePrOpener()
        assert o is not None
```

- [ ] **Source**:
```python
"""PrOpener — abstraction over `gh pr create`.

Production (Phase 5.x): subprocess `gh pr create --base main ...`.
Tests inject FakePrOpener.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict


class PrOpenOutcome(BaseModel):
    """Result of attempting to open a PR."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    success: bool
    pr_url: str | None = None
    error_message: str | None = None


class PrOpener(Protocol):
    async def open(
        self,
        *,
        ticket_key: str,
        branch: str,
        worktree: Path,
        spec_path: Path,
        plan_path: Path,
    ) -> PrOpenOutcome: ...


class FakePrOpener:
    """Test double. Defaults to a canned GitHub URL."""

    _DEFAULT_URL = "https://github.com/myorg/repo/pull/1"

    def __init__(self) -> None:
        self._next_url: str | None = None
        self._next_failure: str | None = None

    def next_url(self, url: str) -> None:
        self._next_url = url

    def fail_next(self, error_message: str) -> None:
        self._next_failure = error_message

    async def open(
        self,
        *,
        ticket_key: str,
        branch: str,
        worktree: Path,
        spec_path: Path,
        plan_path: Path,
    ) -> PrOpenOutcome:
        # parameters unused in fake — accepted for Protocol parity
        del ticket_key, branch, worktree, spec_path, plan_path
        if self._next_failure is not None:
            msg = self._next_failure
            self._next_failure = None
            return PrOpenOutcome(success=False, error_message=msg)
        url = self._next_url or self._DEFAULT_URL
        self._next_url = None
        return PrOpenOutcome(success=True, pr_url=url)
```

Note: `del ticket_key, branch, ...` is the established pattern in this repo for accepting Protocol-parity parameters without triggering ruff's unused-argument rule.

- [ ] **Verify + commit** with subject "Phase 5 P5-T4: PrOpener Protocol + FakePrOpener".

---

### Task 5: WorktreeBaseliner + GateStuckError + ReviseArtifact

Three small types in one task — each is a tiny Protocol/exception so combining keeps the plan compact.

- [ ] **Files**:
  - `src/smith_acp/services/smith_impl/worktree_baseliner.py`
  - `src/smith_acp/services/smith_impl/gate_stuck_error.py`
  - `src/smith_acp/services/smith_impl/revise_artifact.py`
  - `tests/services/smith_impl/test_worktree_baseliner.py`
  - `tests/services/smith_impl/test_revise_artifact.py`

- [ ] **Source** — `gate_stuck_error.py`:
```python
"""GateStuckError — raised when a gate exhausts its rounds with high-sev findings."""
from __future__ import annotations


class GateStuckError(Exception):
    """A pipeline gate exhausted its rounds without converging."""

    def __init__(self, *, gate: str, rounds: int, reason: str) -> None:
        super().__init__(f"gate {gate!r} stuck after {rounds} round(s): {reason}")
        self.gate = gate
        self.rounds = rounds
        self.reason = reason
```

- [ ] **Source** — `worktree_baseliner.py`:
```python
"""WorktreeBaseliner — derives the git_range for an impl diff.

Production (Phase 5.x): runs `git merge-base HEAD origin/main` to get the
baseline commit, returns "<baseline>...HEAD". Tests use FakeWorktreeBaseliner.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol


class WorktreeBaseliner(Protocol):
    async def derive_git_range(self, *, worktree: Path) -> str: ...


class FakeWorktreeBaseliner:
    """Test double — returns a fixed git_range string."""

    def __init__(self, git_range: str = "HEAD~1...HEAD") -> None:
        self._git_range = git_range
        self.calls: list[Path] = []

    async def derive_git_range(self, *, worktree: Path) -> str:
        self.calls.append(worktree)
        return self._git_range
```

- [ ] **Source** — `revise_artifact.py`:
```python
"""ReviseArtifactFn — abstraction over the LLM call that rewrites an artifact.

Given the current artifact + Anderson's findings, produces an updated artifact
in-place (overwrites the file). Production (Phase 5.x) wires this to an LLM
call; Phase 5 uses FakeReviseArtifact that simply appends a marker line per
round (so the test can see revisions happened).
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from smith_acp.protocol import Finding


class ReviseArtifactFn(Protocol):
    async def revise(
        self,
        *,
        artifact_path: Path,
        findings: list[Finding],
        round_num: int,
    ) -> None: ...


class FakeReviseArtifact:
    """Test double — appends a marker line per revision so tests can verify.

    Real production version reads the artifact, prompts the LLM with the
    findings, writes the LLM's output back. This fake just stamps a marker.
    """

    def __init__(self) -> None:
        self.revisions: list[tuple[Path, int]] = []

    async def revise(
        self,
        *,
        artifact_path: Path,
        findings: list[Finding],
        round_num: int,
    ) -> None:
        del findings  # unused in fake
        self.revisions.append((artifact_path, round_num))
        with artifact_path.open("a") as f:
            f.write(f"\n<!-- revised round {round_num} -->\n")
```

- [ ] **Test** — `test_worktree_baseliner.py`:
```python
"""Tests for FakeWorktreeBaseliner."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.worktree_baseliner import (
    FakeWorktreeBaseliner,
    WorktreeBaseliner,
)


class TestFakeWorktreeBaseliner:
    @pytest.mark.asyncio
    async def test_default_range(self) -> None:
        bl = FakeWorktreeBaseliner()
        result = await bl.derive_git_range(worktree=Path("/r"))
        assert result == "HEAD~1...HEAD"
        assert bl.calls == [Path("/r")]

    @pytest.mark.asyncio
    async def test_custom_range(self) -> None:
        bl = FakeWorktreeBaseliner(git_range="abc...HEAD")
        result = await bl.derive_git_range(worktree=Path("/x"))
        assert result == "abc...HEAD"

    def test_protocol_check(self) -> None:
        b: WorktreeBaseliner = FakeWorktreeBaseliner()
        assert b is not None
```

- [ ] **Test** — `test_revise_artifact.py`:
```python
"""Tests for FakeReviseArtifact."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding
from smith_acp.services.smith_impl.revise_artifact import (
    FakeReviseArtifact,
    ReviseArtifactFn,
)


def _finding() -> Finding:
    return Finding(
        severity="high", confidence=90,
        location="x.py:1", issue="bad", suggestion="fix",
    )


class TestFakeReviseArtifact:
    @pytest.mark.asyncio
    async def test_appends_marker(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        artifact.write_text("# original\n")
        rv = FakeReviseArtifact()
        await rv.revise(artifact_path=artifact, findings=[_finding()], round_num=1)
        assert "revised round 1" in artifact.read_text()
        assert rv.revisions == [(artifact, 1)]

    def test_protocol_check(self) -> None:
        r: ReviseArtifactFn = FakeReviseArtifact()
        assert r is not None
```

- [ ] **Verify + commit** with subject "Phase 5 P5-T5: WorktreeBaseliner + GateStuckError + ReviseArtifact".

---

### Task 6: gate_with_anderson_loop — pure helper

The shared loop logic: call Anderson with the current artifact, if there are high-severity findings → revise → next round; else converged. Round-cap = 3.

- [ ] **Files**:
  - `src/smith_acp/services/smith_impl/anderson_loop.py`
  - `tests/services/smith_impl/test_anderson_loop.py`

- [ ] **Source**:
```python
"""gate_with_anderson_loop — runs Anderson review rounds against an artifact.

Pure helper used by all three gates (spec/plan/impl). Caller supplies:
  - a function that takes (round_num) and produces an AndersonInput
  - the anderson factory invoker
  - a revise callback (Phase 5.x: real LLM call)

Returns the (possibly revised) artifact when converged. Raises GateStuckError
if round 3 still has high-severity findings.

The round-cap of 3 is encoded here, not in a prompt — drift-proof.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

from smith_acp.protocol import AndersonInput, ReviewFindings
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.services.smith_impl.revise_artifact import ReviseArtifactFn
from smith_acp.shared.anderson_factory import AndersonFactory


_MAX_ROUNDS = 3


async def gate_with_anderson_loop(
    *,
    gate_name: str,
    artifact_path: Path,
    build_input: Callable[[int], AndersonInput],
    anderson_factory: AndersonFactory,
    reviser: ReviseArtifactFn,
) -> Path:
    """Run up to 3 review rounds; revise between rounds. Raise on no convergence."""
    for round_num in range(1, _MAX_ROUNDS + 1):
        result = await anderson_factory.invoke(build_input(round_num))
        if not isinstance(result, ReviewFindings):
            raise GateStuckError(
                gate=gate_name,
                rounds=round_num,
                reason=f"unexpected non-review output from anderson: {type(result).__name__}",
            )
        high_sev = [f for f in result.findings if f.severity == "high"]
        if not high_sev:
            return artifact_path
        if round_num == _MAX_ROUNDS:
            raise GateStuckError(
                gate=gate_name,
                rounds=round_num,
                reason=f"{len(high_sev)} high-severity finding(s) remain after {_MAX_ROUNDS} rounds",
            )
        await reviser.revise(
            artifact_path=artifact_path,
            findings=result.findings,
            round_num=round_num,
        )
    # unreachable: loop always returns or raises
    raise AssertionError("loop fell through")
```

Note: `AndersonFactory.invoke` returns `TriageDecision | ReviewFindings`. The isinstance check narrows. The signature uses `Callable[[int], AndersonInput]` rather than per-mode helpers; the gate functions construct the right Input variant.

- [ ] **Test**:
```python
"""Tests for gate_with_anderson_loop."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    Finding,
    ReviewFindings,
    SpecReviewInput,
)
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.services.smith_impl.revise_artifact import FakeReviseArtifact
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _build(artifact: Path) -> "callable[[int], SpecReviewInput]":  # type: ignore[name-defined]
    def make(round_num: int) -> SpecReviewInput:
        return SpecReviewInput(
            mode="spec", artifact_path=artifact,
            target_repo=Path("/r"), round=round_num,
        )
    return make


def _high_finding() -> Finding:
    return Finding(
        severity="high", confidence=90,
        location="x.md:1", issue="missing", suggestion="add",
    )


def _low_finding() -> Finding:
    return Finding(
        severity="low", confidence=90,
        location="x.md:1", issue="nit", suggestion="x",
    )


class TestGateWithAndersonLoop:
    @pytest.mark.asyncio
    async def test_converges_on_round_1_no_findings(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        artifact.write_text("# spec")
        anderson = FakeAndersonFactory()
        # Default for a SpecReviewInput is hold, but our Fake returns
        # canned TriageDecisions only. We need ReviewFindings here —
        # register one manually via thread_id-based keying won't work for
        # spec inputs (no thread_id). So we extend the fake: the
        # FakeAndersonFactory in this codebase MUST be extended to accept
        # mode-keyed canned ReviewFindings before this test can run.
```

⚠ STOP — the existing `FakeAndersonFactory` only handles `TriageInput`. It needs to support `SpecReviewInput` / `PlanReviewInput` / `DiffReviewInput` too, returning `ReviewFindings`. We'll extend it.

#### Task 6a: Extend FakeAndersonFactory to support review modes

Before Task 6 proper, we need to broaden `FakeAndersonFactory` to handle all four `AndersonInput` variants. The existing one only handles `TriageInput`.

- [ ] **Files**: `src/smith_acp/shared/anderson_factory.py` (modify), `tests/shared/test_anderson_factory.py` (add coverage)

- [ ] **New source**:
```python
"""AndersonFactory — abstraction over how callers invoke Anderson.

Production: wraps the daemon's worker-spawn mechanism. Tests inject
FakeAndersonFactory, pre-registering responses per mode/thread_id.
"""
from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict

from smith_acp.protocol import (
    AndersonInput,
    AndersonOutput,
    ReviewFindings,
    TriageDecision,
    TriageInput,
)


class AndersonFactory(Protocol):
    """Callable surface for invoking Anderson."""

    async def invoke(self, input: AndersonInput) -> AndersonOutput: ...


class _RecordedCall(BaseModel):
    model_config = ConfigDict(frozen=True)
    mode: str
    key: str


class FakeAndersonFactory:
    """Test double supporting all 4 modes.

    - Triage: register decisions per thread_id; default is "hold".
    - Review (spec/plan/diff): register ReviewFindings per mode; default is empty findings.
    """

    def __init__(self) -> None:
        self._triage_decisions: dict[str, TriageDecision] = {}
        self._review_findings: dict[str, ReviewFindings] = {}
        self._review_findings_queue: dict[str, list[ReviewFindings]] = {}
        self.calls: list[_RecordedCall] = []

    def register_decision(self, *, thread_id: str, decision: TriageDecision) -> None:
        self._triage_decisions[thread_id] = decision

    def register_review(self, *, mode: str, findings: ReviewFindings) -> None:
        """Register one canned review response for the given mode.

        Used for the simple "always return this" case. For per-round
        responses, use register_review_queue.
        """
        self._review_findings[mode] = findings

    def register_review_queue(self, *, mode: str, findings_list: list[ReviewFindings]) -> None:
        """Register a queue of responses (one per round) for the given mode.

        Each call pops the next; once exhausted, falls back to register_review
        or default empty findings.
        """
        self._review_findings_queue[mode] = list(findings_list)

    async def invoke(self, input: AndersonInput) -> AndersonOutput:
        if isinstance(input, TriageInput):
            self.calls.append(_RecordedCall(mode="triage", key=input.thread_id))
            if input.thread_id in self._triage_decisions:
                return self._triage_decisions[input.thread_id]
            return TriageDecision(
                mode="triage",
                decision="hold",
                reason="FakeAndersonFactory: no decision registered; defaulting to hold",
            )
        # Review-mode (spec/plan/diff)
        mode = input.mode
        self.calls.append(_RecordedCall(mode=mode, key=str(getattr(input, "artifact_path", getattr(input, "git_range", "")))))
        queue = self._review_findings_queue.get(mode)
        if queue:
            return queue.pop(0)
        if mode in self._review_findings:
            return self._review_findings[mode]
        return ReviewFindings(mode="review", findings=[])
```

Two test additions in `tests/shared/test_anderson_factory.py`:
```python
import pytest
from pathlib import Path
from smith_acp.protocol import (
    Finding, ReviewFindings, SpecReviewInput,
)


class TestFakeAndersonFactoryReviewMode:
    @pytest.mark.asyncio
    async def test_default_review_empty_findings(self) -> None:
        from smith_acp.shared.anderson_factory import FakeAndersonFactory
        f = FakeAndersonFactory()
        result = await f.invoke(SpecReviewInput(
            mode="spec", artifact_path=Path("/r/s.md"),
            target_repo=Path("/r"), round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert result.findings == []

    @pytest.mark.asyncio
    async def test_register_review_returns_canned(self) -> None:
        from smith_acp.shared.anderson_factory import FakeAndersonFactory
        f = FakeAndersonFactory()
        f.register_review(mode="spec", findings=ReviewFindings(
            mode="review",
            findings=[Finding(
                severity="high", confidence=90,
                location="x.md:1", issue="i", suggestion="s",
            )],
        ))
        result = await f.invoke(SpecReviewInput(
            mode="spec", artifact_path=Path("/r/s.md"),
            target_repo=Path("/r"), round=1,
        ))
        assert isinstance(result, ReviewFindings)
        assert len(result.findings) == 1

    @pytest.mark.asyncio
    async def test_register_review_queue_returns_in_order(self) -> None:
        from smith_acp.shared.anderson_factory import FakeAndersonFactory
        f = FakeAndersonFactory()
        f.register_review_queue(mode="spec", findings_list=[
            ReviewFindings(mode="review", findings=[Finding(
                severity="high", confidence=90,
                location="x", issue="i", suggestion="s",
            )]),
            ReviewFindings(mode="review", findings=[]),
        ])
        r1 = await f.invoke(SpecReviewInput(
            mode="spec", artifact_path=Path("/r/s.md"),
            target_repo=Path("/r"), round=1,
        ))
        r2 = await f.invoke(SpecReviewInput(
            mode="spec", artifact_path=Path("/r/s.md"),
            target_repo=Path("/r"), round=2,
        ))
        assert isinstance(r1, ReviewFindings) and len(r1.findings) == 1
        assert isinstance(r2, ReviewFindings) and len(r2.findings) == 0
```

- [ ] **Verify** the existing triage tests still pass after the source rewrite. Commit Task 6a with subject "Phase 5 P5-T6a: extend FakeAndersonFactory to support review modes".

#### Task 6b: gate_with_anderson_loop tests (resumed)

Resume the loop tests. With the broadened FakeAndersonFactory we can now write:

```python
"""Tests for gate_with_anderson_loop."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    AndersonInput,
    Finding,
    ReviewFindings,
    SpecReviewInput,
)
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.services.smith_impl.revise_artifact import FakeReviseArtifact
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _high_finding() -> Finding:
    return Finding(
        severity="high", confidence=90,
        location="x.md:1", issue="missing", suggestion="add",
    )


def _low_finding() -> Finding:
    return Finding(
        severity="low", confidence=90,
        location="x.md:1", issue="nit", suggestion="x",
    )


def _spec_builder(artifact: Path):
    def make(round_num: int) -> AndersonInput:
        return SpecReviewInput(
            mode="spec", artifact_path=artifact,
            target_repo=Path("/r"), round=round_num,
        )
    return make


class TestGateWithAndersonLoop:
    @pytest.mark.asyncio
    async def test_converges_round_1_no_findings(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        artifact.write_text("# spec")
        anderson = FakeAndersonFactory()  # default = empty findings
        reviser = FakeReviseArtifact()

        result = await gate_with_anderson_loop(
            gate_name="spec",
            artifact_path=artifact,
            build_input=_spec_builder(artifact),
            anderson_factory=anderson,
            reviser=reviser,
        )
        assert result == artifact
        assert reviser.revisions == []   # no revisions happened

    @pytest.mark.asyncio
    async def test_converges_round_1_only_low_findings(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        artifact.write_text("# spec")
        anderson = FakeAndersonFactory()
        anderson.register_review(mode="spec", findings=ReviewFindings(
            mode="review", findings=[_low_finding()],
        ))
        reviser = FakeReviseArtifact()
        result = await gate_with_anderson_loop(
            gate_name="spec",
            artifact_path=artifact,
            build_input=_spec_builder(artifact),
            anderson_factory=anderson,
            reviser=reviser,
        )
        assert result == artifact
        assert reviser.revisions == []

    @pytest.mark.asyncio
    async def test_converges_round_2_after_one_revision(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        artifact.write_text("# spec")
        anderson = FakeAndersonFactory()
        anderson.register_review_queue(mode="spec", findings_list=[
            ReviewFindings(mode="review", findings=[_high_finding()]),
            ReviewFindings(mode="review", findings=[]),
        ])
        reviser = FakeReviseArtifact()
        result = await gate_with_anderson_loop(
            gate_name="spec",
            artifact_path=artifact,
            build_input=_spec_builder(artifact),
            anderson_factory=anderson,
            reviser=reviser,
        )
        assert result == artifact
        assert reviser.revisions == [(artifact, 1)]

    @pytest.mark.asyncio
    async def test_stuck_after_3_rounds_high_sev(self, tmp_path: Path) -> None:
        artifact = tmp_path / "s.md"
        artifact.write_text("# spec")
        anderson = FakeAndersonFactory()
        anderson.register_review(mode="spec", findings=ReviewFindings(
            mode="review", findings=[_high_finding()],
        ))
        reviser = FakeReviseArtifact()
        with pytest.raises(GateStuckError) as exc:
            await gate_with_anderson_loop(
                gate_name="spec",
                artifact_path=artifact,
                build_input=_spec_builder(artifact),
                anderson_factory=anderson,
                reviser=reviser,
            )
        assert exc.value.gate == "spec"
        assert exc.value.rounds == 3
        # 2 revisions (after rounds 1 and 2), then 3rd round still stuck
        assert len(reviser.revisions) == 2
```

- [ ] **Verify + commit** with subject "Phase 5 P5-T6: gate_with_anderson_loop helper".

---

### Task 7: claim_ticket + enrich_brief

Two small pipeline steps in one task.

- [ ] **Files**:
  - `src/smith_acp/services/smith_impl/claim.py`
  - `src/smith_acp/services/smith_impl/enrich.py`
  - `tests/services/smith_impl/test_claim.py`
  - `tests/services/smith_impl/test_enrich.py`

- [ ] **Source** — `claim.py`:
```python
"""claim_ticket — pipeline step that delegates to the injected JiraClaimer."""
from __future__ import annotations

from smith_acp.services.smith_impl.jira_claimer import ClaimOutcome, JiraClaimer


async def claim_ticket(*, ticket_key: str, claimer: JiraClaimer) -> ClaimOutcome:
    """Claim a ticket via the injected JiraClaimer.

    Thin wrapper kept as a function so the pipeline reads top-to-bottom.
    """
    return await claimer.claim(ticket_key=ticket_key)
```

- [ ] **Source** — `enrich.py`:
```python
"""enrich_brief — write a brief.md file for the ticket via one LLM call.

Production: the LLM call reads JIRA ticket details + repo context and produces
a brief. Phase 5 uses an injected callable so the test can short-circuit
the LLM round-trip.
"""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from smith_acp.shared.llm_client import LlmClient


class _BriefDraft(BaseModel):
    """Pydantic envelope around the LLM-produced brief markdown."""
    body: str


_BRIEF_SYSTEM_PROMPT = (
    "You are Smith, writing a one-paragraph brief for the implementation team. "
    "Capture the ticket's user-facing intent, the constraint set, and any "
    "non-obvious context. Output markdown."
)


async def enrich_brief(*, ticket_key: str, brief_dir: Path, llm: LlmClient) -> Path:
    """Produce a brief.md file in brief_dir; return its path."""
    user_prompt = (
        f"Ticket {ticket_key} — write the brief (one paragraph in markdown)."
    )
    draft = await llm.call(
        system=_BRIEF_SYSTEM_PROMPT,
        user=user_prompt,
        output_type=_BriefDraft,
    )
    brief_path = brief_dir / "brief.md"
    brief_path.write_text(draft.body)
    return brief_path
```

- [ ] **Test** — `test_claim.py`:
```python
"""Tests for claim_ticket."""
from __future__ import annotations

import pytest

from smith_acp.services.smith_impl.claim import claim_ticket
from smith_acp.services.smith_impl.jira_claimer import FakeJiraClaimer


class TestClaimTicket:
    @pytest.mark.asyncio
    async def test_succeeds(self) -> None:
        claimer = FakeJiraClaimer()
        result = await claim_ticket(ticket_key="APP-1234", claimer=claimer)
        assert result.success is True
        assert claimer.calls == ["APP-1234"]

    @pytest.mark.asyncio
    async def test_propagates_failure(self) -> None:
        claimer = FakeJiraClaimer()
        claimer.fail_next("transition rejected")
        result = await claim_ticket(ticket_key="x", claimer=claimer)
        assert result.success is False
```

- [ ] **Test** — `test_enrich.py`:
```python
"""Tests for enrich_brief."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.enrich import enrich_brief
from smith_acp.shared import FakeLlmClient


class TestEnrichBrief:
    @pytest.mark.asyncio
    async def test_writes_brief_file(self, tmp_path: Path) -> None:
        from smith_acp.services.smith_impl.enrich import (
            _BriefDraft,  # pyright: ignore[reportPrivateUsage]
        )
        llm = FakeLlmClient(call_script=[
            ("write the brief", _BriefDraft(body="# Ticket APP-1234\n\nBrief text.")),
        ])
        brief_path = await enrich_brief(
            ticket_key="APP-1234", brief_dir=tmp_path, llm=llm,
        )
        assert brief_path == tmp_path / "brief.md"
        assert brief_path.exists()
        assert "Brief text" in brief_path.read_text()
```

- [ ] **Verify + commit** with subject "Phase 5 P5-T7: claim_ticket + enrich_brief".

---

### Task 8: gate_spec + gate_plan

The two artifact gates use identical structure — invoke skill, derive Input via builder, run loop.

- [ ] **Files**:
  - `src/smith_acp/services/smith_impl/spec_gate.py`
  - `src/smith_acp/services/smith_impl/plan_gate.py`
  - `tests/services/smith_impl/test_spec_gate.py`
  - `tests/services/smith_impl/test_plan_gate.py`

- [ ] **Source** — `spec_gate.py`:
```python
"""gate_spec — invoke superpowers:brainstorming, then Anderson spec-mode loop."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import AndersonInput, SpecReviewInput
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.revise_artifact import ReviseArtifactFn
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.skill_runner import SkillRunner


async def gate_spec(
    *,
    brief_path: Path,
    target_repo: Path,
    skill_runner: SkillRunner,
    anderson_factory: AndersonFactory,
    reviser: ReviseArtifactFn,
) -> Path:
    """Produce a converged spec markdown artifact."""
    spec_path = await skill_runner.invoke_skill(
        name="superpowers:brainstorming",
        input={"brief": brief_path.read_text()},
    )

    def build_input(round_num: int) -> AndersonInput:
        return SpecReviewInput(
            mode="spec",
            artifact_path=spec_path,
            target_repo=target_repo,
            round=round_num,
        )

    return await gate_with_anderson_loop(
        gate_name="spec",
        artifact_path=spec_path,
        build_input=build_input,
        anderson_factory=anderson_factory,
        reviser=reviser,
    )
```

- [ ] **Source** — `plan_gate.py`:
```python
"""gate_plan — invoke superpowers:writing-plans, then Anderson plan-mode loop."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import AndersonInput, PlanReviewInput
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.revise_artifact import ReviseArtifactFn
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.skill_runner import SkillRunner


async def gate_plan(
    *,
    spec_path: Path,
    target_repo: Path,
    skill_runner: SkillRunner,
    anderson_factory: AndersonFactory,
    reviser: ReviseArtifactFn,
) -> Path:
    """Produce a converged plan markdown artifact."""
    plan_path = await skill_runner.invoke_skill(
        name="superpowers:writing-plans",
        input={"spec": spec_path.read_text()},
    )

    def build_input(round_num: int) -> AndersonInput:
        return PlanReviewInput(
            mode="plan",
            artifact_path=plan_path,
            target_repo=target_repo,
            round=round_num,
        )

    return await gate_with_anderson_loop(
        gate_name="plan",
        artifact_path=plan_path,
        build_input=build_input,
        anderson_factory=anderson_factory,
        reviser=reviser,
    )
```

- [ ] **Test** — `test_spec_gate.py`:
```python
"""Tests for gate_spec."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.revise_artifact import FakeReviseArtifact
from smith_acp.services.smith_impl.spec_gate import gate_spec
from smith_acp.shared import FakeSkillRunner
from smith_acp.shared.anderson_factory import FakeAndersonFactory


class TestGateSpec:
    @pytest.mark.asyncio
    async def test_invokes_brainstorming_and_returns_converged_path(
        self, tmp_path: Path,
    ) -> None:
        brief = tmp_path / "brief.md"
        brief.write_text("brief contents")
        spec = tmp_path / "spec.md"
        spec.write_text("# spec")

        runner = FakeSkillRunner(script=[("superpowers:brainstorming", spec)])
        anderson = FakeAndersonFactory()  # default empty findings → converged round 1

        result = await gate_spec(
            brief_path=brief,
            target_repo=tmp_path,
            skill_runner=runner,
            anderson_factory=anderson,
            reviser=FakeReviseArtifact(),
        )
        assert result == spec
        assert len(runner.invocations) == 1
        assert runner.invocations[0].name == "superpowers:brainstorming"
```

- [ ] **Test** — `test_plan_gate.py`: symmetric — invokes `superpowers:writing-plans`, returns converged path.

```python
"""Tests for gate_plan."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.plan_gate import gate_plan
from smith_acp.services.smith_impl.revise_artifact import FakeReviseArtifact
from smith_acp.shared import FakeSkillRunner
from smith_acp.shared.anderson_factory import FakeAndersonFactory


class TestGatePlan:
    @pytest.mark.asyncio
    async def test_invokes_writing_plans_and_returns_converged_path(
        self, tmp_path: Path,
    ) -> None:
        spec = tmp_path / "spec.md"
        spec.write_text("# spec")
        plan = tmp_path / "plan.md"
        plan.write_text("# plan")

        runner = FakeSkillRunner(script=[("superpowers:writing-plans", plan)])
        anderson = FakeAndersonFactory()

        result = await gate_plan(
            spec_path=spec,
            target_repo=tmp_path,
            skill_runner=runner,
            anderson_factory=anderson,
            reviser=FakeReviseArtifact(),
        )
        assert result == plan
        assert len(runner.invocations) == 1
        assert runner.invocations[0].name == "superpowers:writing-plans"
```

- [ ] **Verify + commit** with subject "Phase 5 P5-T8: gate_spec + gate_plan".

---

### Task 9: gate_impl + open_pr

- [ ] **Files**:
  - `src/smith_acp/services/smith_impl/impl_gate.py`
  - `src/smith_acp/services/smith_impl/open_pr.py`
  - `tests/services/smith_impl/test_impl_gate.py`
  - `tests/services/smith_impl/test_open_pr.py`

- [ ] **Source** — `impl_gate.py`:
```python
"""gate_impl — invoke superpowers:subagent-driven-development, then Anderson diff-mode loop."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import AndersonInput, DiffReviewInput
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.revise_artifact import ReviseArtifactFn
from smith_acp.services.smith_impl.worktree_baseliner import WorktreeBaseliner
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.skill_runner import SkillRunner


async def gate_impl(
    *,
    plan_path: Path,
    target_repo: Path,
    worktree: Path,
    confident: bool,
    skill_runner: SkillRunner,
    anderson_factory: AndersonFactory,
    reviser: ReviseArtifactFn,
    baseliner: WorktreeBaseliner,
) -> None:
    """Execute the plan via subagent-driven-development; Anderson reviews the diff."""
    await skill_runner.invoke_skill(
        name="superpowers:subagent-driven-development",
        input={"plan": plan_path.read_text(), "confident": confident},
    )
    git_range = await baseliner.derive_git_range(worktree=worktree)

    def build_input(round_num: int) -> AndersonInput:
        return DiffReviewInput(
            mode="diff",
            git_range=git_range,
            target_repo=target_repo,
            worktree=worktree,
            round=round_num,
        )

    # The impl gate's "artifact" is the worktree; we pass plan_path to satisfy
    # gate_with_anderson_loop's revise contract (the reviser doesn't actually
    # edit it for diff mode — Phase 5.x will revise code via a separate edit).
    await gate_with_anderson_loop(
        gate_name="impl",
        artifact_path=plan_path,
        build_input=build_input,
        anderson_factory=anderson_factory,
        reviser=reviser,
    )
```

- [ ] **Source** — `open_pr.py`:
```python
"""open_pr — pipeline step that delegates to the injected PrOpener."""
from __future__ import annotations

from pathlib import Path

from smith_acp.services.smith_impl.pr_opener import PrOpenOutcome, PrOpener


async def open_pr(
    *,
    ticket_key: str,
    branch: str,
    worktree: Path,
    spec_path: Path,
    plan_path: Path,
    opener: PrOpener,
) -> PrOpenOutcome:
    """Open the PR via the injected opener; return the outcome."""
    return await opener.open(
        ticket_key=ticket_key,
        branch=branch,
        worktree=worktree,
        spec_path=spec_path,
        plan_path=plan_path,
    )
```

- [ ] **Test** — `test_impl_gate.py`:
```python
"""Tests for gate_impl."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.impl_gate import gate_impl
from smith_acp.services.smith_impl.revise_artifact import FakeReviseArtifact
from smith_acp.services.smith_impl.worktree_baseliner import FakeWorktreeBaseliner
from smith_acp.shared import FakeSkillRunner
from smith_acp.shared.anderson_factory import FakeAndersonFactory


class TestGateImpl:
    @pytest.mark.asyncio
    async def test_invokes_subagent_skill_and_runs_diff_review(
        self, tmp_path: Path,
    ) -> None:
        plan = tmp_path / "plan.md"
        plan.write_text("# plan")

        runner = FakeSkillRunner(script=[
            ("superpowers:subagent-driven-development", plan),
        ])
        anderson = FakeAndersonFactory()  # default empty → converged round 1

        await gate_impl(
            plan_path=plan,
            target_repo=tmp_path,
            worktree=tmp_path,
            confident=False,
            skill_runner=runner,
            anderson_factory=anderson,
            reviser=FakeReviseArtifact(),
            baseliner=FakeWorktreeBaseliner(),
        )

        assert len(runner.invocations) == 1
        assert runner.invocations[0].name == "superpowers:subagent-driven-development"
        # And anderson was called at least once for the diff review
        assert any(c.mode == "diff" for c in anderson.calls)
```

- [ ] **Test** — `test_open_pr.py`:
```python
"""Tests for open_pr."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.open_pr import open_pr
from smith_acp.services.smith_impl.pr_opener import FakePrOpener


class TestOpenPr:
    @pytest.mark.asyncio
    async def test_returns_pr_url(self, tmp_path: Path) -> None:
        opener = FakePrOpener()
        opener.next_url("https://github.com/myorg/repo/pull/99")
        result = await open_pr(
            ticket_key="APP-1234",
            branch="task/x",
            worktree=tmp_path,
            spec_path=tmp_path / "spec.md",
            plan_path=tmp_path / "plan.md",
            opener=opener,
        )
        assert result.success is True
        assert result.pr_url == "https://github.com/myorg/repo/pull/99"
```

- [ ] **Verify + commit** with subject "Phase 5 P5-T9: gate_impl + open_pr".

---

### Task 10: smith_impl_run — top-level orchestrator

- [ ] **Files**:
  - `src/smith_acp/services/smith_impl/run.py`
  - `tests/services/smith_impl/test_run.py`

- [ ] **Source** — `run.py`:
```python
"""smith_impl_run — top-level orchestrator for one ticket.

Workflow:
  1. claim — transition the JIRA ticket + add label
  2. enrich — produce brief.md
  3. gate_spec — run brainstorming + Anderson spec loop
  4. gate_plan — run writing-plans + Anderson plan loop
  5. gate_impl — run subagent-driven-development + Anderson diff loop
  6. open_pr — open the GitHub PR

Each step short-circuits on failure:
  - claim failure → "error"
  - any GateStuckError → "stuck" with the gate name in reason
  - any other exception → "error" with type+message in reason
  - open_pr failure → "error"

No I/O beyond what injected dependencies do. Production wires Fake* to real
JIRA / gh / git / claude-agent-sdk in Phase 5.x.
"""
from __future__ import annotations

from smith_acp.protocol import ImplementTicketInput, ImplementTicketOutcome
from smith_acp.services.smith_impl.claim import claim_ticket
from smith_acp.services.smith_impl.enrich import enrich_brief
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.services.smith_impl.impl_gate import gate_impl
from smith_acp.services.smith_impl.jira_claimer import JiraClaimer
from smith_acp.services.smith_impl.open_pr import open_pr
from smith_acp.services.smith_impl.plan_gate import gate_plan
from smith_acp.services.smith_impl.pr_opener import PrOpener
from smith_acp.services.smith_impl.revise_artifact import ReviseArtifactFn
from smith_acp.services.smith_impl.spec_gate import gate_spec
from smith_acp.services.smith_impl.worktree_baseliner import WorktreeBaseliner
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient
from smith_acp.shared.skill_runner import SkillRunner


async def smith_impl_run(
    *,
    input: ImplementTicketInput,
    llm: LlmClient,
    skill_runner: SkillRunner,
    anderson_factory: AndersonFactory,
    claimer: JiraClaimer,
    pr_opener: PrOpener,
    reviser: ReviseArtifactFn,
    baseliner: WorktreeBaseliner,
) -> ImplementTicketOutcome:
    """Run one ticket end-to-end."""
    claim_result = await claim_ticket(ticket_key=input.ticket_key, claimer=claimer)
    if not claim_result.success:
        return ImplementTicketOutcome(
            result="error",
            reason=f"claim failed: {claim_result.error_message or 'unknown'}",
        )

    try:
        brief_path = await enrich_brief(
            ticket_key=input.ticket_key,
            brief_dir=input.worktree,
            llm=llm,
        )
        spec_path = await gate_spec(
            brief_path=brief_path,
            target_repo=input.target_repo,
            skill_runner=skill_runner,
            anderson_factory=anderson_factory,
            reviser=reviser,
        )
        plan_path = await gate_plan(
            spec_path=spec_path,
            target_repo=input.target_repo,
            skill_runner=skill_runner,
            anderson_factory=anderson_factory,
            reviser=reviser,
        )
        await gate_impl(
            plan_path=plan_path,
            target_repo=input.target_repo,
            worktree=input.worktree,
            confident=input.confident,
            skill_runner=skill_runner,
            anderson_factory=anderson_factory,
            reviser=reviser,
            baseliner=baseliner,
        )
    except GateStuckError as e:
        return ImplementTicketOutcome(
            result="stuck",
            reason=str(e),
        )

    pr_outcome = await open_pr(
        ticket_key=input.ticket_key,
        branch=input.branch,
        worktree=input.worktree,
        spec_path=spec_path,
        plan_path=plan_path,
        opener=pr_opener,
    )
    if not pr_outcome.success:
        return ImplementTicketOutcome(
            result="error",
            reason=f"pr open failed: {pr_outcome.error_message or 'unknown'}",
        )

    return ImplementTicketOutcome(
        result="success",
        pr_url=pr_outcome.pr_url,
    )
```

- [ ] **Test** — `test_run.py`:
```python
"""Tests for smith_impl_run — top-level orchestrator."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    Finding,
    ImplementTicketInput,
    ImplementTicketOutcome,
    ReviewFindings,
)
from smith_acp.services.smith_impl.enrich import (
    _BriefDraft,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.jira_claimer import FakeJiraClaimer
from smith_acp.services.smith_impl.pr_opener import FakePrOpener
from smith_acp.services.smith_impl.revise_artifact import FakeReviseArtifact
from smith_acp.services.smith_impl.run import smith_impl_run
from smith_acp.services.smith_impl.worktree_baseliner import FakeWorktreeBaseliner
from smith_acp.shared import FakeLlmClient, FakeSkillRunner
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _input(tmp_path: Path) -> ImplementTicketInput:
    return ImplementTicketInput(
        ticket_key="APP-1234",
        target_repo=tmp_path,
        branch="task/x",
        worktree=tmp_path,
    )


def _high_finding() -> Finding:
    return Finding(
        severity="high", confidence=90,
        location="x.md:1", issue="missing", suggestion="add",
    )


class TestSmithImplRun:
    @pytest.mark.asyncio
    async def test_happy_path_success(self, tmp_path: Path) -> None:
        spec = tmp_path / "spec.md"
        spec.write_text("# spec")
        plan = tmp_path / "plan.md"
        plan.write_text("# plan")

        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("write the brief", _BriefDraft(body="# brief")),
            ]),
            skill_runner=FakeSkillRunner(script=[
                ("superpowers:brainstorming", spec),
                ("superpowers:writing-plans", plan),
                ("superpowers:subagent-driven-development", plan),
            ]),
            anderson_factory=FakeAndersonFactory(),
            claimer=FakeJiraClaimer(),
            pr_opener=FakePrOpener(),
            reviser=FakeReviseArtifact(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert isinstance(result, ImplementTicketOutcome)
        assert result.result == "success"
        assert result.pr_url is not None
        assert "github.com" in result.pr_url

    @pytest.mark.asyncio
    async def test_claim_failure_returns_error(self, tmp_path: Path) -> None:
        claimer = FakeJiraClaimer()
        claimer.fail_next("transition rejected")
        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[]),
            skill_runner=FakeSkillRunner(script=[]),
            anderson_factory=FakeAndersonFactory(),
            claimer=claimer,
            pr_opener=FakePrOpener(),
            reviser=FakeReviseArtifact(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert result.result == "error"
        assert "transition rejected" in (result.reason or "")

    @pytest.mark.asyncio
    async def test_spec_gate_stuck_returns_stuck(self, tmp_path: Path) -> None:
        spec = tmp_path / "spec.md"
        spec.write_text("# spec")

        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="spec",
            findings=ReviewFindings(mode="review", findings=[_high_finding()]),
        )

        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("write the brief", _BriefDraft(body="# brief")),
            ]),
            skill_runner=FakeSkillRunner(script=[
                ("superpowers:brainstorming", spec),
            ]),
            anderson_factory=anderson,
            claimer=FakeJiraClaimer(),
            pr_opener=FakePrOpener(),
            reviser=FakeReviseArtifact(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert result.result == "stuck"
        assert "spec" in (result.reason or "")

    @pytest.mark.asyncio
    async def test_pr_open_failure_returns_error(self, tmp_path: Path) -> None:
        spec = tmp_path / "spec.md"
        spec.write_text("# spec")
        plan = tmp_path / "plan.md"
        plan.write_text("# plan")

        opener = FakePrOpener()
        opener.fail_next("no commits to push")

        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("write the brief", _BriefDraft(body="# brief")),
            ]),
            skill_runner=FakeSkillRunner(script=[
                ("superpowers:brainstorming", spec),
                ("superpowers:writing-plans", plan),
                ("superpowers:subagent-driven-development", plan),
            ]),
            anderson_factory=FakeAndersonFactory(),
            claimer=FakeJiraClaimer(),
            pr_opener=opener,
            reviser=FakeReviseArtifact(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert result.result == "error"
        assert "no commits" in (result.reason or "")
```

- [ ] **Verify + commit** with subject "Phase 5 P5-T10: smith_impl_run — top-level orchestrator".

---

### Task 11: Re-export from services + integration smoke test

- [ ] Modify `src/smith_acp/services/__init__.py` to re-export `smith_impl_run` alongside `anderson_run` and `smith_fixer_run`. `__all__` lists all three.
- [ ] Add `tests/services/test_smith_impl_integration.py` smoke test importing all three from the package and verifying they coexist and are distinct.
- [ ] Verify + commit with subject "Phase 5 P5-T11: re-export smith_impl_run + integration smoke test".

---

## Self-review

**Spec coverage**: Phase 5 from the spec is "smith-impl worker (~2 days), each gate invokes a superpowers skill, Python-side Anderson loops between gates, no prose for round caps". Tasks 1-10 cover the orchestration + helpers; Task 11 wires into the package.

**Type discipline**: pydantic v2 for every data type; Protocol for every dependency (JiraClaimer, PrOpener, WorktreeBaseliner, ReviseArtifactFn, SkillRunner, AndersonFactory); custom exception type `GateStuckError`; ImplementTicketOutcome already typed in protocol.

**No external services**: every dependency injected. Tests use only Fake variants. No real Anthropic API, no real gh, no real git, no real JIRA.

**Layering**: AndersonFactory moves to `shared/` (Task 1) so smith-impl doesn't depend on smith-fixer. SkillRunner Protocol formalised in `shared/` (Task 2) alongside the existing FakeSkillRunner.

**Round-cap drift-proofing**: `gate_with_anderson_loop` encodes the 3-round cap as a constant; the gate functions don't see it; the LLM never reads it. Same drift-proofing rationale that gave us the smith-fixer outcome matrix.
