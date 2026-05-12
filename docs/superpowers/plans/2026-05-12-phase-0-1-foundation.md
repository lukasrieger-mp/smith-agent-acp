# Phase 0 + Phase 1 — Skeleton & Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up the `smith-acp` Python project with strict typing tooling, then build the pure-code foundation — typed message envelopes, typed state, typed policy engine, CLAUDE.md hierarchy loader, and a fake LLM client for testing. No daemon, no real LLM calls, no ACP server yet — all of that lands in Phase 2's plan.

**Architecture:** Single Python package `smith_acp` under `src/` layout. Six modules in this phase: `protocol/messages.py` (typed ACP and domain message envelopes), `state/types.py` and `state/store.py` (typed config + persisted state + atomic-rename I/O), `watchdog/policy.py` (pure-function dispatch decisions), `shared/claude_md.py` (CLAUDE.md hierarchy walker), `shared/llm.py` (LlmClient Protocol + FakeLlmClient + FakeSkillRunner for tests). All pure code; every public function fully typed; pyright strict in CI.

**Tech Stack:** Python 3.12+, `pydantic v2`, `typer`, `pyright`, `ruff`, `pytest`, `pytest-asyncio`, `uv` for dep management. No `acp-sdk` calls in this phase yet (declared in deps for Phase 2).

---

## File structure landing in this phase

| File | Responsibility |
|---|---|
| `pyproject.toml` | Project metadata, deps, dev deps, pyright + ruff + pytest config |
| `src/smith_acp/__init__.py` | Package marker |
| `src/smith_acp/cli/__init__.py` | Package marker |
| `src/smith_acp/cli/main.py` | Typer app with `smith --help` working (no real commands yet) |
| `src/smith_acp/protocol/__init__.py` | Package marker |
| `src/smith_acp/protocol/messages.py` | All typed message envelopes — ACP-level wrappers + domain inputs + domain outputs |
| `src/smith_acp/state/__init__.py` | Package marker |
| `src/smith_acp/state/types.py` | Typed state models — WatchdogConfig, ActiveSmiths, PrFixRound, monitor caches, Notification union |
| `src/smith_acp/state/store.py` | StateStore — atomic tmp+rename I/O for every state type |
| `src/smith_acp/watchdog/__init__.py` | Package marker |
| `src/smith_acp/watchdog/policy.py` | Pure decision functions + Skip/Dispatch/Escalate union types |
| `src/smith_acp/shared/__init__.py` | Package marker |
| `src/smith_acp/shared/claude_md.py` | `load_claude_md_hierarchy` walker |
| `src/smith_acp/shared/llm.py` | LlmClient Protocol + FakeLlmClient + FakeSkillRunner |
| `tests/conftest.py` | pytest config + shared fixtures (none needed yet) |
| `tests/protocol/test_messages.py` | Message envelope tests |
| `tests/state/test_types.py` | State type tests |
| `tests/state/test_store.py` | StateStore I/O tests |
| `tests/watchdog/test_policy.py` | Policy engine tests — 100% branch coverage |
| `tests/shared/test_claude_md.py` | Hierarchy walker tests |
| `tests/shared/test_llm.py` | Fake client tests |

---

### Task 1: Initialise the Python project with `uv`

**Files:**
- Create: `pyproject.toml`
- Create: `src/smith_acp/__init__.py`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`
- Create: `.python-version`

- [ ] **Step 1: Init `uv` project**

```bash
cd ~/StudioProjects/smith-agent-acp
uv init --package --no-readme --python 3.12
```

This creates a `pyproject.toml`, a `src/smith_agent_acp/` directory (uv guesses the package name from the repo name), and a `.python-version` pin.

- [ ] **Step 2: Move uv's default package dir to our intended package name**

uv used `smith_agent_acp` (from the repo name); we want `smith_acp` (per the spec). Rename:

```bash
mv src/smith_agent_acp src/smith_acp
```

- [ ] **Step 3: Replace `pyproject.toml` with the project config from the spec**

Overwrite `pyproject.toml` with this exact content:

```toml
[project]
name = "smith-acp"
version = "0.1.0"
description = "Smith Agent rebuild on ACP and the Claude Agent SDK"
readme = "README.md"
requires-python = ">=3.12"
dependencies = [
    "pydantic>=2.7",
    "acp-sdk",
    "claude-agent-sdk",
    "typer>=0.12",
    "httpx>=0.27",
    "watchfiles>=0.22",
    "structlog>=24.4",
]

[dependency-groups]
dev = [
    "pyright>=1.1.380",
    "ruff>=0.6",
    "pytest>=8",
    "pytest-asyncio>=0.24",
    "pytest-cov>=5",
    "respx>=0.21",
    "freezegun>=1.5",
]

[project.scripts]
smith = "smith_acp.cli.main:app"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/smith_acp"]

[tool.pyright]
include = ["src/smith_acp", "tests"]
typeCheckingMode = "strict"
reportMissingTypeStubs = "error"
reportUnknownMemberType = "warning"
reportImplicitOverride = "error"
pythonVersion = "3.12"

[tool.ruff]
src = ["src"]
line-length = 100

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "ANN", "RUF", "TID", "SIM", "UP"]
ignore = ["ANN401"]   # allow Any in narrow places; must be justified in comment

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
```

- [ ] **Step 4: Create the package init files**

```bash
mkdir -p src/smith_acp tests
```

`src/smith_acp/__init__.py`:
```python
"""Smith Agent — ACP rebuild."""
```

`tests/__init__.py`:
```python
```

`tests/conftest.py`:
```python
"""Shared pytest fixtures and configuration."""
```

- [ ] **Step 5: Sync deps**

```bash
uv sync
```

Expected: a `.venv/` appears; `uv.lock` is generated.

- [ ] **Step 6: Sanity-check the toolchain**

```bash
uv run pyright
uv run ruff check
uv run pytest
```

Expected:
- `pyright`: 0 errors
- `ruff`: All checks passed
- `pytest`: `no tests ran` (or `collected 0 items`) — exit 0 is fine

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml uv.lock .python-version src/smith_acp/__init__.py tests/__init__.py tests/conftest.py
git commit -m "Phase 0: init smith-acp Python project with uv + strict tooling

pyproject.toml configures pydantic, acp-sdk, claude-agent-sdk, typer
as runtime deps; pyright strict, ruff, pytest in dev. Toolchain
round-trips: pyright + ruff + pytest all green on the empty project.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: Empty Typer CLI — `smith --help` works

**Files:**
- Create: `src/smith_acp/cli/__init__.py`
- Create: `src/smith_acp/cli/main.py`
- Create: `tests/cli/__init__.py`
- Create: `tests/cli/test_main.py`

- [ ] **Step 1: Write the failing test**

`tests/cli/__init__.py`:
```python
```

`tests/cli/test_main.py`:
```python
"""Smoke tests for the smith CLI entrypoint."""
from __future__ import annotations

from typer.testing import CliRunner

from smith_acp.cli.main import app


def test_cli_shows_help() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "smith" in result.stdout.lower()


def test_cli_has_no_commands_yet() -> None:
    """Phase 0+1: the CLI is just the empty Typer app. Commands land in Phase 2."""
    runner = CliRunner()
    result = runner.invoke(app, [])
    # Empty Typer apps with no commands exit 0 and show help.
    assert result.exit_code in (0, 2)   # 2 = usage error on some Typer versions for no-subcommand
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/cli/test_main.py -v
```
Expected: FAIL with `ModuleNotFoundError: No module named 'smith_acp.cli'` or similar.

- [ ] **Step 3: Write minimal implementation**

```bash
mkdir -p src/smith_acp/cli
```

`src/smith_acp/cli/__init__.py`:
```python
```

`src/smith_acp/cli/main.py`:
```python
"""The `smith` CLI entrypoint. Phase 0+1 scope: empty Typer app.

Real commands (`watchdog start`, `implement`, etc.) land in Phase 2
once the daemon and ACP client integration exist.
"""
from __future__ import annotations

import typer

app = typer.Typer(
    name="smith",
    help="Smith Agent — autonomous JIRA-to-PR implementation. ACP-based rebuild.",
    no_args_is_help=True,
)


if __name__ == "__main__":
    app()
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/cli/test_main.py -v
```
Expected: both tests PASS.

- [ ] **Step 5: Run pyright + ruff to verify cleanliness**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues from both.

- [ ] **Step 6: Verify the installed `smith` script works**

```bash
uv run smith --help
```
Expected: prints the Typer help; mentions "Smith Agent".

- [ ] **Step 7: Commit**

```bash
git add src/smith_acp/cli/ tests/cli/
git commit -m "Phase 0: empty Typer CLI — \`smith --help\` works

Establishes the CLI entry point and binary registration. Real commands
land in Phase 2 once the daemon exists.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: Typed domain message envelopes (worker inputs)

**Files:**
- Create: `src/smith_acp/protocol/__init__.py`
- Create: `src/smith_acp/protocol/messages.py`
- Create: `tests/protocol/__init__.py`
- Create: `tests/protocol/test_messages.py`

- [ ] **Step 1: Write the failing test**

`tests/protocol/__init__.py`:
```python
```

`tests/protocol/test_messages.py`:
```python
"""Tests for typed ACP-domain message envelopes."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.protocol.messages import (
    FixPrRoundInput,
    ImplementTicketInput,
    LogEntry,
)


class TestImplementTicketInput:
    def test_minimal_valid(self) -> None:
        msg = ImplementTicketInput(
            ticket_key="APP-1234",
            target_repo=Path("/repos/myapp"),
            branch="task/app-1234-foo",
            worktree=Path("/repos/myapp/.smith/worktrees/app-1234"),
        )
        assert msg.dry_run is False
        assert msg.confident is False

    def test_optional_flags(self) -> None:
        msg = ImplementTicketInput(
            ticket_key="APP-1234",
            target_repo=Path("/repos/myapp"),
            branch="task/app-1234-foo",
            worktree=Path("/repos/myapp/.smith/worktrees/app-1234"),
            dry_run=True,
            confident=True,
        )
        assert msg.dry_run is True
        assert msg.confident is True

    def test_missing_required_field_raises(self) -> None:
        with pytest.raises(ValidationError):
            ImplementTicketInput(   # type: ignore[call-arg]   # intentional missing fields
                ticket_key="APP-1234",
            )

    def test_extra_field_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            ImplementTicketInput.model_validate({
                "ticket_key": "APP-1234",
                "target_repo": "/repos/myapp",
                "branch": "task/x",
                "worktree": "/repos/myapp/.smith/worktrees/x",
                "spurious_field": "nope",
            })


class TestFixPrRoundInput:
    def test_minimal_valid(self) -> None:
        msg = FixPrRoundInput(
            pr_number=891,
            branch="task/app-1234-foo",
            target_repo=Path("/repos/myapp"),
            worktree=Path("/repos/myapp/.smith/worktrees/app-1234"),
        )
        assert msg.dry_run is False

    def test_pr_number_must_be_positive(self) -> None:
        with pytest.raises(ValidationError):
            FixPrRoundInput(
                pr_number=0,
                branch="task/x",
                target_repo=Path("/repos/x"),
                worktree=Path("/repos/x/.smith/worktrees/y"),
            )


class TestLogEntry:
    def test_basic(self) -> None:
        from datetime import datetime, UTC
        entry = LogEntry(
            timestamp=datetime(2026, 5, 12, 12, 0, tzinfo=UTC),
            event="gate.spec.pass",
            details={"rounds": 1, "high_findings": 0},
        )
        assert entry.event == "gate.spec.pass"
        # Round-trip through JSON
        roundtripped = LogEntry.model_validate_json(entry.model_dump_json())
        assert roundtripped == entry
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/protocol/test_messages.py -v
```
Expected: FAIL with `ModuleNotFoundError: No module named 'smith_acp.protocol'`.

- [ ] **Step 3: Write the implementation**

```bash
mkdir -p src/smith_acp/protocol
```

`src/smith_acp/protocol/__init__.py`:
```python
```

`src/smith_acp/protocol/messages.py`:
```python
"""Typed message envelopes used between the daemon and workers.

Every payload that crosses an ACP boundary is one of these models.
Pydantic validation at the protocol layer makes "the LLM should
return JSON matching this shape" enforceable as code — a malformed
envelope fails validation before any orchestration logic sees it.

Domain inputs live here. Domain outputs live in the same module (see
below) for cohesion — input/output schemas evolve together per agent.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


_STRICT_CONFIG = ConfigDict(extra="forbid")


# ─── Worker inputs ──────────────────────────────────────────────────────────

class ImplementTicketInput(BaseModel):
    """Input to the smith-impl worker — implement one JIRA ticket end-to-end."""
    model_config = _STRICT_CONFIG

    ticket_key: str = Field(..., min_length=1)
    target_repo: Path
    branch: str = Field(..., min_length=1)
    worktree: Path
    dry_run: bool = False
    confident: bool = False


class FixPrRoundInput(BaseModel):
    """Input to the smith-fixer worker — one round of PR review feedback."""
    model_config = _STRICT_CONFIG

    pr_number: int = Field(..., gt=0)
    branch: str = Field(..., min_length=1)
    target_repo: Path
    worktree: Path
    dry_run: bool = False


# ─── Shared types ───────────────────────────────────────────────────────────

class LogEntry(BaseModel):
    """A single structured log entry emitted by a worker, carried in outcomes."""
    model_config = _STRICT_CONFIG

    timestamp: datetime
    event: str = Field(..., min_length=1)
    details: dict[str, Any] = Field(default_factory=dict)
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/protocol/test_messages.py -v
```
Expected: all 6 tests PASS.

- [ ] **Step 5: Run pyright + ruff**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues.

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/protocol/ tests/protocol/
git commit -m "Phase 1: domain inputs — ImplementTicketInput, FixPrRoundInput, LogEntry

Pydantic v2 envelopes with frozen=False (mutable for builder ergonomics
in tests) but extra='forbid' to catch typos at validation time.
Field constraints (min_length, gt) push input contract into code.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: Review-request inputs (Anderson modes) and triage proposal

**Files:**
- Modify: `src/smith_acp/protocol/messages.py`
- Modify: `tests/protocol/test_messages.py`

- [ ] **Step 1: Extend the test file with the new types**

Append to `tests/protocol/test_messages.py`:

```python
from smith_acp.protocol.messages import (
    DiffReviewInput,
    PlanReviewInput,
    SpecReviewInput,
    TriageInput,
)


class TestReviewInputs:
    def test_spec_review_round_must_be_positive(self) -> None:
        msg = SpecReviewInput(
            mode="spec",
            artifact_path=Path("/repos/x/docs/spec.md"),
            target_repo=Path("/repos/x"),
            round=1,
        )
        assert msg.round == 1
        with pytest.raises(ValidationError):
            SpecReviewInput(
                mode="spec",
                artifact_path=Path("/repos/x/docs/spec.md"),
                target_repo=Path("/repos/x"),
                round=0,
            )

    def test_diff_review_requires_worktree(self) -> None:
        msg = DiffReviewInput(
            mode="diff",
            git_range="origin/develop...HEAD",
            target_repo=Path("/repos/x"),
            worktree=Path("/repos/x/.smith/worktrees/y"),
            round=1,
        )
        assert msg.git_range == "origin/develop...HEAD"

    def test_plan_review_distinct_from_spec(self) -> None:
        # The `mode` literal differentiates them.
        plan = PlanReviewInput(
            mode="plan",
            artifact_path=Path("/repos/x/docs/plan.md"),
            target_repo=Path("/repos/x"),
            round=1,
        )
        assert plan.mode == "plan"


class TestTriageInput:
    def test_basic(self) -> None:
        msg = TriageInput(
            mode="triage",
            thread_id="PRRT_abc123",
            finding_summary="Reviewer says null check is missing",
            proposed_action="dismiss-not-applicable",
            smith_reasoning="The cast happens after an explicit isNullOrEmpty check.",
            target_repo=Path("/repos/x"),
            worktree=Path("/repos/x/.smith/worktrees/y"),
        )
        assert msg.proposed_action == "dismiss-not-applicable"

    def test_invalid_action_rejected(self) -> None:
        with pytest.raises(ValidationError):
            TriageInput.model_validate({
                "mode": "triage",
                "thread_id": "PRRT_x",
                "finding_summary": "x",
                "proposed_action": "ignore",   # not a valid Literal
                "smith_reasoning": "x",
                "target_repo": "/repos/x",
                "worktree": "/repos/x/wt",
            })
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/protocol/test_messages.py -v
```
Expected: FAIL with `ImportError` for the four new symbols.

- [ ] **Step 3: Extend `src/smith_acp/protocol/messages.py`**

Append to the file:

```python
# ─── Anderson review-request inputs (discriminated union by `mode`) ─────────

class SpecReviewInput(BaseModel):
    """Anderson reviews a spec markdown file."""
    model_config = _STRICT_CONFIG

    mode: Literal["spec"]
    artifact_path: Path
    target_repo: Path
    round: int = Field(..., ge=1, le=3)


class PlanReviewInput(BaseModel):
    """Anderson reviews a plan markdown file."""
    model_config = _STRICT_CONFIG

    mode: Literal["plan"]
    artifact_path: Path
    target_repo: Path
    round: int = Field(..., ge=1, le=3)


class DiffReviewInput(BaseModel):
    """Anderson reviews a git diff range."""
    model_config = _STRICT_CONFIG

    mode: Literal["diff"]
    git_range: str = Field(..., min_length=1)
    target_repo: Path
    worktree: Path
    round: int = Field(..., ge=1, le=3)


class TriageInput(BaseModel):
    """Anderson validates Smith's per-finding dismissal proposal."""
    model_config = _STRICT_CONFIG

    mode: Literal["triage"]
    thread_id: str = Field(..., min_length=1)
    finding_summary: str = Field(..., min_length=1)
    proposed_action: Literal["dismiss-not-applicable", "dismiss-not-worth-it"]
    smith_reasoning: str = Field(..., min_length=1)
    target_repo: Path
    worktree: Path


AndersonInput = SpecReviewInput | PlanReviewInput | DiffReviewInput | TriageInput
"""Discriminated union the anderson agent dispatches on at run-start."""
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/protocol/test_messages.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Run pyright + ruff**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues.

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/protocol/messages.py tests/protocol/test_messages.py
git commit -m "Phase 1: anderson review-request inputs + triage proposal

SpecReviewInput, PlanReviewInput, DiffReviewInput, TriageInput.
Mode field is a Literal for pyright-checkable discriminated dispatch
in the anderson worker. AndersonInput type alias unions all four.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 5: Worker outputs — outcomes, findings, triage decisions

**Files:**
- Modify: `src/smith_acp/protocol/messages.py`
- Modify: `tests/protocol/test_messages.py`

- [ ] **Step 1: Extend the test file**

Append to `tests/protocol/test_messages.py`:

```python
from smith_acp.protocol.messages import (
    Finding,
    FixerOutcome,
    ImplementTicketOutcome,
    ReviewFindings,
    ThreadEscalation,
    TriageDecision,
)


class TestFinding:
    def test_valid_high_confidence(self) -> None:
        f = Finding(
            severity="high",
            confidence=85,
            location="src/foo.kt:42",
            issue="NPE when upstream returns empty Optional",
            suggestion="Use Optional.orElseThrow with explicit message",
        )
        assert f.confidence == 85

    def test_confidence_must_be_80_or_above(self) -> None:
        # ≥80 is the spec's filter threshold; the model enforces it.
        with pytest.raises(ValidationError):
            Finding(
                severity="low",
                confidence=70,
                location="x:1",
                issue="x",
                suggestion="x",
            )


class TestReviewFindings:
    def test_empty_findings_is_valid(self) -> None:
        result = ReviewFindings(mode="review", findings=[])
        assert result.findings == []

    def test_multiple_findings(self) -> None:
        result = ReviewFindings(
            mode="review",
            findings=[
                Finding(severity="high", confidence=90, location="a:1", issue="x", suggestion="y"),
                Finding(severity="medium", confidence=85, location="b:2", issue="x", suggestion="y"),
            ],
        )
        assert len(result.findings) == 2


class TestTriageDecision:
    def test_drop(self) -> None:
        d = TriageDecision(mode="triage", decision="drop", reason="Smith's read of the code is correct")
        assert d.decision == "drop"

    def test_invalid_decision_rejected(self) -> None:
        with pytest.raises(ValidationError):
            TriageDecision.model_validate({
                "mode": "triage",
                "decision": "maybe",
                "reason": "x",
            })


class TestImplementTicketOutcome:
    def test_success(self) -> None:
        outcome = ImplementTicketOutcome(
            result="success",
            pr_url="https://github.com/x/y/pull/1",
            log_entries=[],
        )
        assert outcome.result == "success"
        assert outcome.reason is None

    def test_stuck_requires_reason_pattern(self) -> None:
        # `reason` is optional in the model itself; convention is that callers
        # set it when result != "success". We don't enforce that with a
        # validator here — it'd add complexity for a soft rule. Test that the
        # field is at least settable.
        outcome = ImplementTicketOutcome(
            result="stuck",
            reason="spec gate not converging after 3 rounds",
            log_entries=[],
        )
        assert outcome.reason == "spec gate not converging after 3 rounds"


class TestFixerOutcome:
    def test_converged_with_counts(self) -> None:
        outcome = FixerOutcome(
            result="converged",
            fix_count=0,
            dismiss_count=3,
        )
        assert outcome.escalations == []

    def test_with_escalations(self) -> None:
        outcome = FixerOutcome(
            result="continuing",
            fix_count=2,
            dismiss_count=1,
            escalations=[
                ThreadEscalation(thread_id="PRRT_x", reason="needs cross-team input"),
            ],
        )
        assert len(outcome.escalations) == 1
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/protocol/test_messages.py -v
```
Expected: FAIL with `ImportError` for the new symbols.

- [ ] **Step 3: Extend `src/smith_acp/protocol/messages.py`**

Append to the file:

```python
# ─── Outputs ────────────────────────────────────────────────────────────────

class Finding(BaseModel):
    """A single review finding from anderson, post-confidence-filter."""
    model_config = _STRICT_CONFIG

    severity: Literal["high", "medium", "low"]
    confidence: int = Field(..., ge=80, le=100)
    location: str = Field(..., min_length=1)
    issue: str = Field(..., min_length=1)
    suggestion: str = Field(..., min_length=1)


class ReviewFindings(BaseModel):
    """Anderson's reply for spec/plan/diff modes."""
    model_config = _STRICT_CONFIG

    mode: Literal["review"]
    findings: list[Finding] = Field(default_factory=list)


class TriageDecision(BaseModel):
    """Anderson's reply for triage mode — validates a Smith dismissal proposal."""
    model_config = _STRICT_CONFIG

    mode: Literal["triage"]
    decision: Literal["drop", "hold", "escalate"]
    reason: str = Field(..., min_length=1)


AndersonOutput = ReviewFindings | TriageDecision


class ThreadEscalation(BaseModel):
    """A thread Anderson escalated to human review during a fixer round."""
    model_config = _STRICT_CONFIG

    thread_id: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1)


class ImplementTicketOutcome(BaseModel):
    """Smith-impl's final outcome."""
    model_config = _STRICT_CONFIG

    result: Literal["success", "stuck", "error"]
    reason: str | None = None
    pr_url: str | None = None
    log_entries: list[LogEntry] = Field(default_factory=list)


class FixerOutcome(BaseModel):
    """Smith-fixer's final outcome — one round."""
    model_config = _STRICT_CONFIG

    result: Literal["converged", "continuing", "stuck", "degenerate", "error"]
    reason: str | None = None
    fix_count: int = Field(default=0, ge=0)
    dismiss_count: int = Field(default=0, ge=0)
    escalations: list[ThreadEscalation] = Field(default_factory=list)
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/protocol/test_messages.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Run pyright + ruff**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues.

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/protocol/messages.py tests/protocol/test_messages.py
git commit -m "Phase 1: worker outputs — Finding, ReviewFindings, TriageDecision, Outcomes

Confidence field on Finding has ge=80 — the spec's filter threshold
becomes a validation rule, not a Python post-step. Empty findings
list is valid (Anderson says 'nothing high-confidence here').
ImplementTicketOutcome + FixerOutcome cover the full result enums.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 6: WatchdogConfig state type

**Files:**
- Create: `src/smith_acp/state/__init__.py`
- Create: `src/smith_acp/state/types.py`
- Create: `tests/state/__init__.py`
- Create: `tests/state/test_types.py`

- [ ] **Step 1: Write the failing test**

`tests/state/__init__.py`:
```python
```

`tests/state/test_types.py`:
```python
"""Tests for persisted state types."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.state.types import WatchdogConfig


class TestWatchdogConfig:
    def test_minimal_required(self) -> None:
        config = WatchdogConfig(
            target_repo=Path("/repos/myapp"),
            jira_project_key="APP",
        )
        assert config.max_concurrent_impl_smiths == 2
        assert config.max_concurrent_fixer_smiths == 2
        assert config.max_fix_rounds == 5
        assert config.jira_story_points_field == "customfield_10026"
        assert config.polling_minutes == 30

    def test_override_caps(self) -> None:
        config = WatchdogConfig(
            target_repo=Path("/repos/myapp"),
            jira_project_key="APP",
            max_concurrent_impl_smiths=3,
            max_concurrent_fixer_smiths=4,
            max_fix_rounds=10,
        )
        assert config.max_concurrent_impl_smiths == 3

    def test_caps_out_of_range_rejected(self) -> None:
        with pytest.raises(ValidationError):
            WatchdogConfig(
                target_repo=Path("/repos/myapp"),
                jira_project_key="APP",
                max_concurrent_impl_smiths=0,
            )
        with pytest.raises(ValidationError):
            WatchdogConfig(
                target_repo=Path("/repos/myapp"),
                jira_project_key="APP",
                max_concurrent_impl_smiths=999,
            )

    def test_frozen(self) -> None:
        """Config is immutable after creation — daemon reads it once at startup."""
        config = WatchdogConfig(target_repo=Path("/repos/x"), jira_project_key="X")
        with pytest.raises(ValidationError):
            config.max_concurrent_impl_smiths = 5   # type: ignore[misc]

    def test_extra_field_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            WatchdogConfig.model_validate({
                "target_repo": "/repos/x",
                "jira_project_key": "X",
                "spurious": "no",
            })

    def test_round_trip_json(self) -> None:
        config = WatchdogConfig(
            target_repo=Path("/repos/myapp"),
            jira_project_key="APP",
            max_fix_rounds=7,
        )
        roundtripped = WatchdogConfig.model_validate_json(config.model_dump_json())
        assert roundtripped == config
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/state/test_types.py -v
```
Expected: FAIL with `ModuleNotFoundError: No module named 'smith_acp.state'`.

- [ ] **Step 3: Write the implementation**

```bash
mkdir -p src/smith_acp/state
```

`src/smith_acp/state/__init__.py`:
```python
```

`src/smith_acp/state/types.py`:
```python
"""Persisted state models — pydantic-typed JSON files on disk.

Every state type here has:
- `extra='forbid'` to catch typos in hand-edited JSON
- Field constraints (Field(ge=, le=, min_length=, etc.)) where applicable
- Frozen=True for config (read-once at startup); mutable for runtime state
"""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class WatchdogConfig(BaseModel):
    """Daemon-level configuration. Read once at startup; immutable thereafter.

    Lives at `<target_repo>/.smith/config.json`. Operator edits via
    `smith config set <key> <value>` (which validates the resulting file
    before writing). Restart-the-daemon to apply changes.
    """
    model_config = ConfigDict(frozen=True, extra="forbid")

    target_repo: Path
    max_concurrent_impl_smiths: int = Field(default=2, ge=1, le=10)
    max_concurrent_fixer_smiths: int = Field(default=2, ge=1, le=10)
    max_fix_rounds: int = Field(default=5, ge=1, le=20)
    jira_project_key: str = Field(..., min_length=1)
    jira_story_points_field: str = "customfield_10026"
    jira_sprint_field: str = "customfield_10020"
    jira_eligible_status: str = "Ready for Development"
    jira_claim_status: str = "In Progress"
    polling_minutes: int = Field(default=30, ge=1, le=1440)
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/state/test_types.py -v
```
Expected: all 6 tests PASS.

- [ ] **Step 5: Run pyright + ruff**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues.

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/state/__init__.py src/smith_acp/state/types.py tests/state/__init__.py tests/state/test_types.py
git commit -m "Phase 1: WatchdogConfig — frozen, validated, JSON-round-trippable

Field constraints push 'caps must be 1..10' and 'max_fix_rounds 1..20'
into the type system; out-of-range values fail validation, not a code
check. Frozen=True because the daemon reads config once at startup
and any mutation would invalidate that contract.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 7: ActiveSmiths state type with helper methods

**Files:**
- Modify: `src/smith_acp/state/types.py`
- Modify: `tests/state/test_types.py`

- [ ] **Step 1: Extend the test file**

Append to `tests/state/test_types.py`:

```python
from datetime import datetime, UTC

from smith_acp.state.types import ActiveSmithPair, ActiveSmiths


class TestActiveSmithPair:
    def test_basic(self) -> None:
        pair = ActiveSmithPair(
            smith_name="smith-impl-APP-1234",
            role="impl",
            subject="APP-1234",
            run_id="run_abc",
            started_at=datetime(2026, 5, 12, tzinfo=UTC),
        )
        assert pair.worker_socket is None

    def test_role_literal_enforced(self) -> None:
        with pytest.raises(ValidationError):
            ActiveSmithPair.model_validate({
                "smith_name": "x",
                "role": "ticket",   # legacy v1 value; rejected
                "subject": "x",
                "run_id": "x",
                "started_at": "2026-05-12T00:00:00Z",
            })


class TestActiveSmiths:
    def _pair(self, name: str, role: str, subject: str) -> ActiveSmithPair:
        return ActiveSmithPair(
            smith_name=name,
            role=role,   # type: ignore[arg-type]
            subject=subject,
            run_id=f"run_{name}",
            started_at=datetime(2026, 5, 12, tzinfo=UTC),
        )

    def test_count_empty(self) -> None:
        state = ActiveSmiths()
        assert state.count() == 0
        assert state.count(role="impl") == 0
        assert state.count(role="fixer") == 0

    def test_count_by_role(self) -> None:
        state = ActiveSmiths()
        state.add(self._pair("smith-impl-APP-1", "impl", "APP-1"))
        state.add(self._pair("smith-impl-APP-2", "impl", "APP-2"))
        state.add(self._pair("smith-fixer-pr-100", "fixer", "100"))
        assert state.count() == 3
        assert state.count(role="impl") == 2
        assert state.count(role="fixer") == 1

    def test_has_subject(self) -> None:
        state = ActiveSmiths()
        state.add(self._pair("smith-impl-APP-1", "impl", "APP-1"))
        assert state.has_subject("APP-1") is True
        assert state.has_subject("APP-2") is False

    def test_add_duplicate_smith_name_raises(self) -> None:
        state = ActiveSmiths()
        state.add(self._pair("smith-impl-APP-1", "impl", "APP-1"))
        with pytest.raises(ValueError, match="already active"):
            state.add(self._pair("smith-impl-APP-1", "impl", "APP-1"))

    def test_remove_by_name(self) -> None:
        state = ActiveSmiths()
        state.add(self._pair("smith-impl-APP-1", "impl", "APP-1"))
        state.add(self._pair("smith-impl-APP-2", "impl", "APP-2"))
        state.remove_by_name("smith-impl-APP-1")
        assert state.count() == 1
        assert state.has_subject("APP-1") is False
        assert state.has_subject("APP-2") is True

    def test_remove_by_name_missing_is_noop(self) -> None:
        state = ActiveSmiths()
        state.remove_by_name("nonexistent")   # must not raise
        assert state.count() == 0

    def test_round_trip_json(self) -> None:
        state = ActiveSmiths()
        state.add(self._pair("smith-impl-APP-1", "impl", "APP-1"))
        roundtripped = ActiveSmiths.model_validate_json(state.model_dump_json())
        assert roundtripped == state
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/state/test_types.py -v
```
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Extend `src/smith_acp/state/types.py`**

Append to the file:

```python
from datetime import datetime
from typing import Literal


class ActiveSmithPair(BaseModel):
    """One entry in the active-smiths roster — a spawned worker pair."""
    model_config = ConfigDict(extra="forbid")

    smith_name: str = Field(..., min_length=1)
    role: Literal["impl", "fixer"]
    subject: str = Field(..., min_length=1)
    run_id: str = Field(..., min_length=1)
    started_at: datetime
    worker_socket: Path | None = None


class ActiveSmiths(BaseModel):
    """The full active-smiths roster — cap accounting state."""
    model_config = ConfigDict(extra="forbid")

    pairs: list[ActiveSmithPair] = Field(default_factory=list)

    def count(self, role: Literal["impl", "fixer"] | None = None) -> int:
        if role is None:
            return len(self.pairs)
        return sum(1 for p in self.pairs if p.role == role)

    def has_subject(self, subject: str) -> bool:
        return any(p.subject == subject for p in self.pairs)

    def add(self, pair: ActiveSmithPair) -> None:
        if any(p.smith_name == pair.smith_name for p in self.pairs):
            raise ValueError(f"smith {pair.smith_name!r} already active")
        self.pairs.append(pair)

    def remove_by_name(self, smith_name: str) -> None:
        """No-op if the name isn't present — idempotent on cleanup paths."""
        self.pairs = [p for p in self.pairs if p.smith_name != smith_name]
```

(Note: the imports at top of the file need updating to include `datetime` and `Literal`. Make sure those are added to the existing import block.)

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/state/test_types.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Run pyright + ruff**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues.

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/state/types.py tests/state/test_types.py
git commit -m "Phase 1: ActiveSmiths roster with typed count/has-subject/add/remove

Helper methods on the model (count by role, has_subject, add, remove)
keep the dispatcher's policy code expressive. add() raises on duplicate
smith_name (the daemon's contract); remove_by_name() is idempotent.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 8: PrFixRound, monitor caches, notification union

**Files:**
- Modify: `src/smith_acp/state/types.py`
- Modify: `tests/state/test_types.py`

- [ ] **Step 1: Extend the test file**

Append to `tests/state/test_types.py`:

```python
from typing import Literal

from smith_acp.state.types import (
    MonitorCadence,
    MonitorThreadCache,
    Notification,
    PrFixRound,
)


class TestPrFixRound:
    def test_defaults(self) -> None:
        round_state = PrFixRound(
            pr_number=891,
            first_round_at=datetime(2026, 5, 12, tzinfo=UTC),
            last_round_at=datetime(2026, 5, 12, tzinfo=UTC),
        )
        assert round_state.rounds == 0
        assert round_state.fix_total == 0
        assert round_state.dismiss_total == 0
        assert round_state.augment_trigger_count == 0

    def test_round_trip(self) -> None:
        original = PrFixRound(
            pr_number=891,
            rounds=3,
            fix_total=4,
            dismiss_total=7,
            augment_trigger_count=4,
            first_round_at=datetime(2026, 5, 12, tzinfo=UTC),
            last_round_at=datetime(2026, 5, 12, 16, tzinfo=UTC),
        )
        roundtripped = PrFixRound.model_validate_json(original.model_dump_json())
        assert roundtripped == original


class TestMonitorCadence:
    def test_defaults(self) -> None:
        c = MonitorCadence()
        assert c.quiet_cycles == 0
        assert c.interval_seconds == 60
        assert c.last_emit_at is None


class TestMonitorThreadCache:
    def test_basic(self) -> None:
        cache = MonitorThreadCache(
            pr_number=891,
            unresolved_thread_ids=["PRRT_a", "PRRT_b"],
            last_polled_at=datetime(2026, 5, 12, tzinfo=UTC),
        )
        assert len(cache.unresolved_thread_ids) == 2


class TestNotification:
    def test_jira_candidates(self) -> None:
        n = Notification(
            type="jira.new_candidates",
            received_at=datetime(2026, 5, 12, tzinfo=UTC),
            payload={"keys": ["APP-1", "APP-2"]},
        )
        assert n.type == "jira.new_candidates"

    def test_invalid_type_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Notification.model_validate({
                "type": "not.a.real.type",
                "received_at": "2026-05-12T00:00:00Z",
                "payload": {},
            })
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/state/test_types.py -v
```
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Extend `src/smith_acp/state/types.py`**

Append to the file:

```python
from typing import Any


class PrFixRound(BaseModel):
    """Per-PR fix-round counter — drives the round-cap escalation policy."""
    model_config = ConfigDict(extra="forbid")

    pr_number: int = Field(..., gt=0)
    rounds: int = Field(default=0, ge=0)
    fix_total: int = Field(default=0, ge=0)
    dismiss_total: int = Field(default=0, ge=0)
    augment_trigger_count: int = Field(default=0, ge=0)
    first_round_at: datetime
    last_round_at: datetime


class MonitorCadence(BaseModel):
    """Current cadence state of the pr-comments monitor."""
    model_config = ConfigDict(extra="forbid")

    quiet_cycles: int = Field(default=0, ge=0)
    interval_seconds: int = Field(default=60, ge=1)
    last_emit_at: datetime | None = None


class MonitorThreadCache(BaseModel):
    """The pr-comments monitor's last-known thread list for one PR.

    Used to compute diffs between polls — what threads are NEW.
    """
    model_config = ConfigDict(extra="forbid")

    pr_number: int = Field(..., gt=0)
    unresolved_thread_ids: list[str] = Field(default_factory=list)
    last_polled_at: datetime


class Notification(BaseModel):
    """Append-only typed log of notifications the daemon received/emitted."""
    model_config = ConfigDict(extra="forbid")

    type: Literal[
        "jira.new_candidates",
        "pr.new_comments",
        "stop.requested",
        "stop.lifted",
    ]
    received_at: datetime
    payload: dict[str, Any] = Field(default_factory=dict)
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/state/test_types.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Run pyright + ruff**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues.

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/state/types.py tests/state/test_types.py
git commit -m "Phase 1: PrFixRound + monitor caches + Notification union

Closes out state/types.py. Notification.type is a Literal of the four
event names; the daemon's dispatcher matches on it exhaustively.
PrFixRound carries the round-counter state that drives round-cap
escalation in policy.evaluate_pr_comments().

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 9: StateStore with atomic tmp+rename I/O

**Files:**
- Create: `src/smith_acp/state/store.py`
- Create: `tests/state/test_store.py`

- [ ] **Step 1: Write the failing test**

`tests/state/test_store.py`:
```python
"""Tests for the StateStore — typed disk I/O with atomic semantics."""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.state.store import StateStore
from smith_acp.state.types import (
    ActiveSmithPair,
    ActiveSmiths,
    Notification,
    PrFixRound,
    WatchdogConfig,
)


@pytest.fixture
def target_repo(tmp_path: Path) -> Path:
    """A target-repo-like tmp_path with .smith/ ready."""
    (tmp_path / ".smith").mkdir()
    return tmp_path


class TestActiveSmithsIO:
    def test_load_missing_returns_empty(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        result = store.load_active_smiths()
        assert result == ActiveSmiths()

    def test_save_then_load_roundtrip(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        state = ActiveSmiths()
        state.add(ActiveSmithPair(
            smith_name="smith-impl-APP-1",
            role="impl",
            subject="APP-1",
            run_id="r1",
            started_at=datetime(2026, 5, 12, tzinfo=UTC),
        ))
        store.save_active_smiths(state)
        loaded = store.load_active_smiths()
        assert loaded == state

    def test_save_is_atomic_via_tmp_rename(self, target_repo: Path) -> None:
        """Concurrent reader sees either the old file or the new file — never a partial write."""
        store = StateStore(target_repo)
        state = ActiveSmiths()
        store.save_active_smiths(state)
        # After save, no .tmp file should be lingering.
        tmp_files = list((target_repo / ".smith" / "state").glob("*.tmp"))
        assert tmp_files == []

    def test_load_invalid_json_raises_validation_error(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        bad_path = target_repo / ".smith" / "state" / "active_smiths.json"
        bad_path.parent.mkdir(parents=True, exist_ok=True)
        bad_path.write_text('{"pairs": [{"role": "ticket"}]}')   # legacy v1 role
        with pytest.raises(ValidationError):
            store.load_active_smiths()


class TestWatchdogConfigIO:
    def test_load_missing_raises(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        with pytest.raises(FileNotFoundError):
            store.load_config()

    def test_save_then_load(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        config = WatchdogConfig(
            target_repo=target_repo,
            jira_project_key="APP",
            max_fix_rounds=7,
        )
        store.save_config(config)
        loaded = store.load_config()
        assert loaded == config


class TestPrFixRoundIO:
    def test_load_missing_returns_none(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        assert store.load_pr_fix_round(891) is None

    def test_save_then_load(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        now = datetime(2026, 5, 12, tzinfo=UTC)
        round_state = PrFixRound(
            pr_number=891,
            rounds=3,
            first_round_at=now,
            last_round_at=now,
        )
        store.save_pr_fix_round(round_state)
        loaded = store.load_pr_fix_round(891)
        assert loaded == round_state

    def test_delete_pr_fix_round(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        now = datetime(2026, 5, 12, tzinfo=UTC)
        store.save_pr_fix_round(PrFixRound(
            pr_number=891,
            rounds=1,
            first_round_at=now,
            last_round_at=now,
        ))
        store.delete_pr_fix_round(891)
        assert store.load_pr_fix_round(891) is None

    def test_delete_missing_is_noop(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        store.delete_pr_fix_round(99999)   # must not raise


class TestNotificationLog:
    def test_append_creates_jsonl(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        store.append_notification(Notification(
            type="jira.new_candidates",
            received_at=datetime(2026, 5, 12, tzinfo=UTC),
            payload={"keys": ["APP-1"]},
        ))
        log_path = target_repo / ".smith" / "state" / "notifications.jsonl"
        assert log_path.exists()
        lines = log_path.read_text().splitlines()
        assert len(lines) == 1
        assert "jira.new_candidates" in lines[0]

    def test_append_multiple(self, target_repo: Path) -> None:
        store = StateStore(target_repo)
        for i in range(3):
            store.append_notification(Notification(
                type="pr.new_comments",
                received_at=datetime(2026, 5, 12, tzinfo=UTC),
                payload={"pr": i},
            ))
        log_path = target_repo / ".smith" / "state" / "notifications.jsonl"
        lines = log_path.read_text().splitlines()
        assert len(lines) == 3
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/state/test_store.py -v
```
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write the implementation**

`src/smith_acp/state/store.py`:
```python
"""StateStore — the only thing that touches disk for typed state.

Reads load JSON into typed pydantic models; writes serialise via
model_dump_json() and use tmp+rename for atomicity. The daemon is the
single writer for every state file, so we don't need cross-process
locking — atomic rename guarantees readers see a consistent file.
"""
from __future__ import annotations

from pathlib import Path

from smith_acp.state.types import (
    ActiveSmiths,
    Notification,
    PrFixRound,
    WatchdogConfig,
)


class StateStore:
    """All disk I/O for typed state. One instance per target repo."""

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
        """Write `content` to `path` atomically via tmp + rename."""
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(content)
        tmp.replace(path)   # POSIX rename(2) is atomic on the same filesystem
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/state/test_store.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Run pyright + ruff**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues.

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/state/store.py tests/state/test_store.py
git commit -m "Phase 1: StateStore — typed atomic I/O for all persisted state

tmp+rename for every save_*() — readers see whole files or old files,
never partial writes. Notification log is append-only JSONL.
Load-missing returns sensible defaults (ActiveSmiths()) or None where
absence is meaningful (load_pr_fix_round → None for 'this PR has no
rounds yet').

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 10: Policy engine — decision union types

**Files:**
- Create: `src/smith_acp/watchdog/__init__.py`
- Create: `src/smith_acp/watchdog/policy.py`
- Create: `tests/watchdog/__init__.py`
- Create: `tests/watchdog/test_policy.py`

- [ ] **Step 1: Write the failing test for the decision types**

`tests/watchdog/__init__.py`:
```python
```

`tests/watchdog/test_policy.py`:
```python
"""Tests for the policy engine — pure decision functions and their union types."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from smith_acp.protocol.messages import ImplementTicketInput
from smith_acp.watchdog.policy import Dispatch, Escalate, Skip


class TestDispatch:
    def test_basic_impl_dispatch(self) -> None:
        d = Dispatch(
            role="impl",
            subject="APP-1234",
            smith_name="smith-impl-APP-1234",
            worker_input=ImplementTicketInput(
                ticket_key="APP-1234",
                target_repo=Path("/repos/x"),
                branch="task/x",
                worktree=Path("/repos/x/.smith/worktrees/x"),
            ),
        )
        assert d.role == "impl"

    def test_role_literal_enforced(self) -> None:
        with pytest.raises(ValidationError):
            Dispatch.model_validate({
                "role": "bogus",
                "subject": "x",
                "smith_name": "x",
                "worker_input": {
                    "ticket_key": "x",
                    "target_repo": "/r",
                    "branch": "b",
                    "worktree": "/w",
                },
            })


class TestSkip:
    def test_basic(self) -> None:
        s = Skip(reason="impl cap 2/2")
        assert s.reason == "impl cap 2/2"

    def test_empty_reason_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Skip(reason="")


class TestEscalate:
    def test_basic(self) -> None:
        e = Escalate(
            pr_number=891,
            summary_comment="Smith fix loop reached 5 rounds without converging.",
        )
        assert e.label == "needs-human-attention"   # default
        assert e.pr_number == 891
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/watchdog/test_policy.py -v
```
Expected: FAIL with `ModuleNotFoundError: No module named 'smith_acp.watchdog'`.

- [ ] **Step 3: Write the implementation**

```bash
mkdir -p src/smith_acp/watchdog
```

`src/smith_acp/watchdog/__init__.py`:
```python
```

`src/smith_acp/watchdog/policy.py`:
```python
"""Pure-function policy engine for the watchdog daemon.

Every dispatch decision (cap, round-cap, kill-switch, in-flight) is a
pure function returning a typed Decision union. No I/O, no LLM calls.
The dispatcher executes whatever the policy returns.

This is where the 'code, not prose' thesis pays off most directly:
- Caps are arithmetic on typed state
- Round-cap escalation is a comparison + a string render
- The Decision union is exhaustive, so the dispatcher's match
  statement is checked by pyright
"""
from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field

from smith_acp.protocol.messages import (
    FixPrRoundInput,
    ImplementTicketInput,
)


class Dispatch(BaseModel):
    """The dispatcher should spawn a worker with this input."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    role: Literal["impl", "fixer"]
    subject: str = Field(..., min_length=1)
    smith_name: str = Field(..., min_length=1)
    worker_input: ImplementTicketInput | FixPrRoundInput


class Skip(BaseModel):
    """The dispatcher should do nothing — reason for the structured log."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: str = Field(..., min_length=1)


class Escalate(BaseModel):
    """The dispatcher should label the PR and post the summary comment."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    pr_number: int = Field(..., gt=0)
    label: str = "needs-human-attention"
    summary_comment: str = Field(..., min_length=1)


Decision: TypeAlias = Dispatch | Skip | Escalate
"""Every policy function returns one of these. The dispatcher matches exhaustively."""
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/watchdog/test_policy.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Run pyright + ruff**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues.

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/watchdog/__init__.py src/smith_acp/watchdog/policy.py tests/watchdog/__init__.py tests/watchdog/test_policy.py
git commit -m "Phase 1: policy decision types — Dispatch | Skip | Escalate

The Decision union the policy engine returns. Frozen + extra='forbid'
because these are immutable decisions consumed by the dispatcher.
Dispatch carries the typed worker input, ready to ACP-run.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 11: `evaluate_jira_candidates` policy function

**Files:**
- Modify: `src/smith_acp/watchdog/policy.py`
- Modify: `tests/watchdog/test_policy.py`

- [ ] **Step 1: Extend the test file**

Append to `tests/watchdog/test_policy.py`:

```python
from datetime import UTC, datetime

from smith_acp.state.types import ActiveSmithPair, ActiveSmiths, WatchdogConfig
from smith_acp.watchdog.policy import evaluate_jira_candidates


def _config(tmp_path: Path) -> WatchdogConfig:
    return WatchdogConfig(target_repo=tmp_path, jira_project_key="APP")


def _pair(name: str, role: str, subject: str) -> ActiveSmithPair:
    return ActiveSmithPair(
        smith_name=name,
        role=role,   # type: ignore[arg-type]
        subject=subject,
        run_id=f"r_{name}",
        started_at=datetime(2026, 5, 12, tzinfo=UTC),
    )


class TestEvaluateJiraCandidates:
    def test_skips_when_stopped(self, tmp_path: Path) -> None:
        decision = evaluate_jira_candidates(
            candidates=["APP-1"],
            active=ActiveSmiths(),
            config=_config(tmp_path),
            watchdog_mode="full",
            stop_active=True,
        )
        assert isinstance(decision, Skip)
        assert "stopped" in decision.reason

    def test_skips_in_pr_only_mode(self, tmp_path: Path) -> None:
        decision = evaluate_jira_candidates(
            candidates=["APP-1"],
            active=ActiveSmiths(),
            config=_config(tmp_path),
            watchdog_mode="pr-only",
            stop_active=False,
        )
        assert isinstance(decision, Skip)
        assert "pr-only" in decision.reason

    def test_skips_when_impl_cap_hit(self, tmp_path: Path) -> None:
        active = ActiveSmiths()
        active.add(_pair("smith-impl-APP-2", "impl", "APP-2"))
        active.add(_pair("smith-impl-APP-3", "impl", "APP-3"))
        decision = evaluate_jira_candidates(
            candidates=["APP-1"],
            active=active,
            config=_config(tmp_path),   # default max_concurrent_impl_smiths=2
            watchdog_mode="full",
            stop_active=False,
        )
        assert isinstance(decision, Skip)
        assert "impl cap 2/2" in decision.reason

    def test_skips_when_all_candidates_in_flight(self, tmp_path: Path) -> None:
        active = ActiveSmiths()
        active.add(_pair("smith-impl-APP-1", "impl", "APP-1"))
        decision = evaluate_jira_candidates(
            candidates=["APP-1"],
            active=active,
            config=_config(tmp_path),
            watchdog_mode="full",
            stop_active=False,
        )
        assert isinstance(decision, Skip)
        assert "already in flight" in decision.reason

    def test_dispatches_first_unclaimed_candidate(self, tmp_path: Path) -> None:
        active = ActiveSmiths()
        active.add(_pair("smith-impl-APP-1", "impl", "APP-1"))
        # APP-1 is in flight; APP-2 is not.
        decision = evaluate_jira_candidates(
            candidates=["APP-1", "APP-2", "APP-3"],
            active=active,
            config=_config(tmp_path),
            watchdog_mode="full",
            stop_active=False,
        )
        assert isinstance(decision, Dispatch)
        assert decision.role == "impl"
        assert decision.subject == "APP-2"
        assert decision.smith_name == "smith-impl-APP-2"

    def test_dispatches_first_candidate_when_empty(self, tmp_path: Path) -> None:
        decision = evaluate_jira_candidates(
            candidates=["APP-5"],
            active=ActiveSmiths(),
            config=_config(tmp_path),
            watchdog_mode="full",
            stop_active=False,
        )
        assert isinstance(decision, Dispatch)
        assert decision.subject == "APP-5"

    def test_returns_skip_when_no_candidates(self, tmp_path: Path) -> None:
        decision = evaluate_jira_candidates(
            candidates=[],
            active=ActiveSmiths(),
            config=_config(tmp_path),
            watchdog_mode="full",
            stop_active=False,
        )
        assert isinstance(decision, Skip)
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/watchdog/test_policy.py -v
```
Expected: FAIL with `ImportError: cannot import name 'evaluate_jira_candidates'`.

- [ ] **Step 3: Extend `src/smith_acp/watchdog/policy.py`**

Append to the file:

```python
from pathlib import Path
from typing import Sequence

from smith_acp.state.types import ActiveSmiths, WatchdogConfig


def evaluate_jira_candidates(
    candidates: Sequence[str],
    active: ActiveSmiths,
    config: WatchdogConfig,
    watchdog_mode: Literal["full", "pr-only"],
    stop_active: bool,
) -> Decision:
    """Decide what to do when the JIRA poller surfaces candidate ticket keys.

    Order of checks:
      1. Kill switch (stop_active)
      2. Mode gate (pr-only ignores JIRA notifications)
      3. Cap arithmetic (max_concurrent_impl_smiths)
      4. Pick first candidate not already in flight
    """
    if stop_active:
        return Skip(reason="stopped")

    if watchdog_mode == "pr-only":
        return Skip(reason="pr-only mode")

    impl_count = active.count(role="impl")
    if impl_count >= config.max_concurrent_impl_smiths:
        return Skip(reason=f"impl cap {impl_count}/{config.max_concurrent_impl_smiths}")

    for ticket in candidates:
        if not active.has_subject(ticket):
            return Dispatch(
                role="impl",
                subject=ticket,
                smith_name=f"smith-impl-{ticket}",
                worker_input=_build_impl_input(ticket, config),
            )

    if not candidates:
        return Skip(reason="no candidates")
    return Skip(reason="all candidates already in flight")


def _build_impl_input(ticket_key: str, config: WatchdogConfig) -> ImplementTicketInput:
    """Build the worker input given a ticket key.

    Branch and worktree are placeholders that the dispatcher overrides
    before spawning — the daemon computes them at dispatch time, not in
    policy. The placeholder keeps Dispatch.worker_input typed without
    requiring policy to know branch-naming rules.
    """
    return ImplementTicketInput(
        ticket_key=ticket_key,
        target_repo=config.target_repo,
        branch=f"task/{ticket_key.lower()}-PLACEHOLDER",
        worktree=config.target_repo / ".smith" / "worktrees" / ticket_key.lower(),
    )
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/watchdog/test_policy.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Run pyright + ruff**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues.

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/watchdog/policy.py tests/watchdog/test_policy.py
git commit -m "Phase 1: evaluate_jira_candidates policy function

Pure function: takes typed state + config, returns a typed Decision.
No I/O. Five branches covered by exhaustive tests — stopped, pr-only,
cap-hit, all-in-flight, dispatch. Branch name in the worker_input is
a placeholder the dispatcher rewrites at spawn time.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 12: `evaluate_pr_comments` policy function (round-cap + escalation)

**Files:**
- Modify: `src/smith_acp/watchdog/policy.py`
- Modify: `tests/watchdog/test_policy.py`

- [ ] **Step 1: Extend the test file**

Append to `tests/watchdog/test_policy.py`:

```python
from smith_acp.state.types import PrFixRound
from smith_acp.watchdog.policy import evaluate_pr_comments


class TestEvaluatePrComments:
    def test_skips_when_stopped(self, tmp_path: Path) -> None:
        decision = evaluate_pr_comments(
            pr_number=891,
            branch="task/x",
            active=ActiveSmiths(),
            rounds=None,
            config=_config(tmp_path),
            stop_active=True,
        )
        assert isinstance(decision, Skip)
        assert "stopped" in decision.reason

    def test_skips_when_pr_already_in_flight(self, tmp_path: Path) -> None:
        active = ActiveSmiths()
        active.add(_pair("smith-fixer-pr-891", "fixer", "891"))
        decision = evaluate_pr_comments(
            pr_number=891,
            branch="task/x",
            active=active,
            rounds=None,
            config=_config(tmp_path),
            stop_active=False,
        )
        assert isinstance(decision, Skip)
        assert "already on this PR" in decision.reason

    def test_skips_when_fixer_cap_hit(self, tmp_path: Path) -> None:
        active = ActiveSmiths()
        active.add(_pair("smith-fixer-pr-1", "fixer", "1"))
        active.add(_pair("smith-fixer-pr-2", "fixer", "2"))
        decision = evaluate_pr_comments(
            pr_number=891,
            branch="task/x",
            active=active,
            rounds=None,
            config=_config(tmp_path),   # default max_concurrent_fixer_smiths=2
            stop_active=False,
        )
        assert isinstance(decision, Skip)
        assert "fixer cap 2/2" in decision.reason

    def test_escalates_at_round_cap(self, tmp_path: Path) -> None:
        now = datetime(2026, 5, 12, tzinfo=UTC)
        rounds = PrFixRound(pr_number=891, rounds=5, first_round_at=now, last_round_at=now)
        decision = evaluate_pr_comments(
            pr_number=891,
            branch="task/x",
            active=ActiveSmiths(),
            rounds=rounds,
            config=_config(tmp_path),   # default max_fix_rounds=5
            stop_active=False,
        )
        assert isinstance(decision, Escalate)
        assert decision.pr_number == 891
        assert decision.label == "needs-human-attention"
        assert "5" in decision.summary_comment

    def test_dispatches_below_round_cap(self, tmp_path: Path) -> None:
        now = datetime(2026, 5, 12, tzinfo=UTC)
        rounds = PrFixRound(pr_number=891, rounds=2, first_round_at=now, last_round_at=now)
        decision = evaluate_pr_comments(
            pr_number=891,
            branch="task/app-1234",
            active=ActiveSmiths(),
            rounds=rounds,
            config=_config(tmp_path),
            stop_active=False,
        )
        assert isinstance(decision, Dispatch)
        assert decision.role == "fixer"
        assert decision.subject == "891"
        assert decision.smith_name == "smith-fixer-pr-891"

    def test_dispatches_when_no_rounds_yet(self, tmp_path: Path) -> None:
        decision = evaluate_pr_comments(
            pr_number=891,
            branch="task/app-1234",
            active=ActiveSmiths(),
            rounds=None,
            config=_config(tmp_path),
            stop_active=False,
        )
        assert isinstance(decision, Dispatch)
        assert decision.smith_name == "smith-fixer-pr-891"
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/watchdog/test_policy.py -v
```
Expected: FAIL with `ImportError: cannot import name 'evaluate_pr_comments'`.

- [ ] **Step 3: Extend `src/smith_acp/watchdog/policy.py`**

Append to the file:

```python
from smith_acp.state.types import PrFixRound


def evaluate_pr_comments(
    pr_number: int,
    branch: str,
    active: ActiveSmiths,
    rounds: PrFixRound | None,
    config: WatchdogConfig,
    stop_active: bool,
) -> Decision:
    """Decide what to do when the pr-comments poller reports new threads.

    Order of checks:
      1. Kill switch
      2. PR already in flight (single fixer per PR at a time)
      3. Cap arithmetic (max_concurrent_fixer_smiths)
      4. Round-cap escalation (rounds >= max_fix_rounds → Escalate)
      5. Dispatch a fixer pair
    """
    if stop_active:
        return Skip(reason="stopped")

    if active.has_subject(str(pr_number)):
        return Skip(reason=f"fixer already on this PR ({pr_number})")

    fixer_count = active.count(role="fixer")
    if fixer_count >= config.max_concurrent_fixer_smiths:
        return Skip(reason=f"fixer cap {fixer_count}/{config.max_concurrent_fixer_smiths}")

    current_rounds = rounds.rounds if rounds is not None else 0
    if current_rounds >= config.max_fix_rounds:
        return Escalate(
            pr_number=pr_number,
            summary_comment=_render_escalation_comment(pr_number, current_rounds, config),
        )

    return Dispatch(
        role="fixer",
        subject=str(pr_number),
        smith_name=f"smith-fixer-pr-{pr_number}",
        worker_input=FixPrRoundInput(
            pr_number=pr_number,
            branch=branch,
            target_repo=config.target_repo,
            worktree=config.target_repo / ".smith" / "worktrees" / f"pr-{pr_number}",
        ),
    )


def _render_escalation_comment(pr_number: int, rounds: int, config: WatchdogConfig) -> str:
    """Render the summary comment posted on round-cap escalation."""
    return (
        f"Smith fix loop reached {rounds} rounds without converging.\n\n"
        f"Current unresolved threads need human review.\n\n"
        f"To resume after human intervention, delete:\n"
        f"  {config.target_repo}/.smith/state/pr_fix_rounds/pr-{pr_number}.json"
    )
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/watchdog/test_policy.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Run pyright + ruff**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues.

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/watchdog/policy.py tests/watchdog/test_policy.py
git commit -m "Phase 1: evaluate_pr_comments — fixer dispatch with round-cap escalation

The round-cap escalation that took several commits to get right in
smith-agent v1 is now five lines of typed code: read rounds.rounds,
compare to config.max_fix_rounds, return Escalate. The summary
comment is rendered in a single helper; no LLM, no skill prose.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 13: `apply_fixer_outcome` — pure state transform for round counter

**Files:**
- Modify: `src/smith_acp/watchdog/policy.py`
- Modify: `tests/watchdog/test_policy.py`

- [ ] **Step 1: Extend the test file**

Append to `tests/watchdog/test_policy.py`:

```python
from smith_acp.protocol.messages import FixerOutcome
from smith_acp.watchdog.policy import apply_fixer_outcome


class TestApplyFixerOutcome:
    def test_first_round_creates_state(self) -> None:
        now = datetime(2026, 5, 12, 14, tzinfo=UTC)
        outcome = FixerOutcome(result="continuing", fix_count=2, dismiss_count=1)
        result = apply_fixer_outcome(current=None, outcome=outcome, pr_number=891, now=now)
        assert result.pr_number == 891
        assert result.rounds == 1
        assert result.fix_total == 2
        assert result.dismiss_total == 1
        assert result.augment_trigger_count == 1   # continuing → +1
        assert result.first_round_at == now
        assert result.last_round_at == now

    def test_subsequent_round_accumulates(self) -> None:
        first = datetime(2026, 5, 12, 14, tzinfo=UTC)
        later = datetime(2026, 5, 12, 16, tzinfo=UTC)
        current = PrFixRound(
            pr_number=891, rounds=2, fix_total=3, dismiss_total=4,
            augment_trigger_count=2, first_round_at=first, last_round_at=first,
        )
        outcome = FixerOutcome(result="continuing", fix_count=1, dismiss_count=2)
        result = apply_fixer_outcome(current=current, outcome=outcome, pr_number=891, now=later)
        assert result.rounds == 3
        assert result.fix_total == 4
        assert result.dismiss_total == 6
        assert result.augment_trigger_count == 3
        assert result.first_round_at == first   # sticky
        assert result.last_round_at == later    # advances

    def test_converged_outcome_does_not_increment_trigger_count(self) -> None:
        first = datetime(2026, 5, 12, 14, tzinfo=UTC)
        later = datetime(2026, 5, 12, 16, tzinfo=UTC)
        current = PrFixRound(
            pr_number=891, rounds=2, augment_trigger_count=2,
            first_round_at=first, last_round_at=first,
        )
        outcome = FixerOutcome(result="converged", fix_count=0, dismiss_count=3)
        result = apply_fixer_outcome(current=current, outcome=outcome, pr_number=891, now=later)
        assert result.rounds == 3
        assert result.augment_trigger_count == 2   # converged → no Augment retrigger

    def test_stuck_outcome_does_not_increment_trigger_count(self) -> None:
        first = datetime(2026, 5, 12, 14, tzinfo=UTC)
        later = datetime(2026, 5, 12, 16, tzinfo=UTC)
        current = PrFixRound(
            pr_number=891, rounds=1, augment_trigger_count=1,
            first_round_at=first, last_round_at=first,
        )
        outcome = FixerOutcome(result="stuck", reason="quality check failed", fix_count=1)
        result = apply_fixer_outcome(current=current, outcome=outcome, pr_number=891, now=later)
        assert result.rounds == 2
        assert result.augment_trigger_count == 1   # stuck → no retrigger
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/watchdog/test_policy.py -v
```
Expected: FAIL with `ImportError: cannot import name 'apply_fixer_outcome'`.

- [ ] **Step 3: Extend `src/smith_acp/watchdog/policy.py`**

Append to the file:

```python
from datetime import datetime

from smith_acp.protocol.messages import FixerOutcome


def apply_fixer_outcome(
    current: PrFixRound | None,
    outcome: FixerOutcome,
    pr_number: int,
    now: datetime,
) -> PrFixRound:
    """Pure transform: given current round state and a fresh outcome, return the new round state.

    - rounds: always +1 (we ran a round)
    - fix_total, dismiss_total: accumulate from the outcome
    - augment_trigger_count: +1 only if the outcome was 'continuing' (Augment was re-triggered)
    - first_round_at: sticky on first call, preserved on subsequent calls
    - last_round_at: always set to `now`
    """
    base = current or PrFixRound(
        pr_number=pr_number,
        first_round_at=now,
        last_round_at=now,
    )
    triggered = 1 if outcome.result == "continuing" else 0
    return base.model_copy(update={
        "rounds": base.rounds + 1,
        "fix_total": base.fix_total + outcome.fix_count,
        "dismiss_total": base.dismiss_total + outcome.dismiss_count,
        "augment_trigger_count": base.augment_trigger_count + triggered,
        "last_round_at": now,
    })
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/watchdog/test_policy.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Run pyright + ruff**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues.

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/watchdog/policy.py tests/watchdog/test_policy.py
git commit -m "Phase 1: apply_fixer_outcome — pure state transform for round counter

Frozen-pydantic + model_copy(update=) gives immutable round-counter
transitions. Augment_trigger_count only increments on 'continuing'
outcomes — converged/stuck/degenerate/error don't post a new Augment
review, so the counter shouldn't advance.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 14: CLAUDE.md hierarchy walker

**Files:**
- Create: `src/smith_acp/shared/__init__.py`
- Create: `src/smith_acp/shared/claude_md.py`
- Create: `tests/shared/__init__.py`
- Create: `tests/shared/test_claude_md.py`

- [ ] **Step 1: Write the failing test**

`tests/shared/__init__.py`:
```python
```

`tests/shared/test_claude_md.py`:
```python
"""Tests for the CLAUDE.md hierarchy walker."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.shared.claude_md import load_claude_md_hierarchy


class TestLoadClaudeMdHierarchy:
    def test_empty_when_no_files(self, tmp_path: Path) -> None:
        ctx = load_claude_md_hierarchy(worktree=tmp_path, target_repo=tmp_path)
        assert ctx.sources == []
        assert ctx.rendered == ""

    def test_loads_target_root_only(self, tmp_path: Path) -> None:
        (tmp_path / "CLAUDE.md").write_text("# Target conventions\nUse Kotlin.\n")
        ctx = load_claude_md_hierarchy(worktree=tmp_path, target_repo=tmp_path)
        assert len(ctx.sources) == 1
        assert ctx.sources[0].path == tmp_path / "CLAUDE.md"
        assert ctx.sources[0].is_local is False
        assert "Use Kotlin" in ctx.rendered

    def test_loads_local_and_non_local_in_order(self, tmp_path: Path) -> None:
        (tmp_path / "CLAUDE.md").write_text("BASE")
        (tmp_path / "CLAUDE.local.md").write_text("LOCAL_OVERRIDE")
        ctx = load_claude_md_hierarchy(worktree=tmp_path, target_repo=tmp_path)
        assert len(ctx.sources) == 2
        # Non-local first (less specific), local second (more specific overrides)
        assert ctx.sources[0].is_local is False
        assert ctx.sources[1].is_local is True
        # Rendered order matches source order
        assert ctx.rendered.index("BASE") < ctx.rendered.index("LOCAL_OVERRIDE")

    def test_walks_from_target_down_to_worktree(self, tmp_path: Path) -> None:
        target = tmp_path
        worktree = target / "subdir" / "nested" / "worktree"
        worktree.mkdir(parents=True)
        (target / "CLAUDE.md").write_text("TARGET_ROOT")
        (target / "subdir" / "CLAUDE.md").write_text("SUBDIR_LEVEL")
        (worktree / "CLAUDE.md").write_text("WORKTREE_LEVEL")
        ctx = load_claude_md_hierarchy(worktree=worktree, target_repo=target)
        paths = [s.path.relative_to(target) for s in ctx.sources]
        # Most-general first, most-specific last
        assert paths == [
            Path("CLAUDE.md"),
            Path("subdir/CLAUDE.md"),
            Path("subdir/nested/worktree/CLAUDE.md"),
        ]
        # Rendered preserves that order
        assert ctx.rendered.index("TARGET_ROOT") < ctx.rendered.index("SUBDIR_LEVEL")
        assert ctx.rendered.index("SUBDIR_LEVEL") < ctx.rendered.index("WORKTREE_LEVEL")

    def test_does_not_ascend_above_target(self, tmp_path: Path) -> None:
        """Even if there's a CLAUDE.md above target_repo, we don't load it."""
        outside = tmp_path / "outside"
        target = outside / "target"
        worktree = target / "wt"
        worktree.mkdir(parents=True)
        (outside / "CLAUDE.md").write_text("OUTSIDE_PARENT")
        (target / "CLAUDE.md").write_text("INSIDE_TARGET")
        ctx = load_claude_md_hierarchy(worktree=worktree, target_repo=target)
        assert "OUTSIDE_PARENT" not in ctx.rendered
        assert "INSIDE_TARGET" in ctx.rendered

    def test_skips_missing_files_silently(self, tmp_path: Path) -> None:
        target = tmp_path
        worktree = target / "wt"
        worktree.mkdir()
        (worktree / "CLAUDE.md").write_text("ONLY_WORKTREE")
        ctx = load_claude_md_hierarchy(worktree=worktree, target_repo=target)
        # target has no CLAUDE.md, worktree does — only one source
        assert len(ctx.sources) == 1
        assert "ONLY_WORKTREE" in ctx.rendered

    def test_worktree_must_be_under_target(self, tmp_path: Path) -> None:
        unrelated = tmp_path / "elsewhere"
        target = tmp_path / "target"
        unrelated.mkdir()
        target.mkdir()
        with pytest.raises(ValueError, match="not a descendant"):
            load_claude_md_hierarchy(worktree=unrelated, target_repo=target)
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/shared/test_claude_md.py -v
```
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write the implementation**

```bash
mkdir -p src/smith_acp/shared
```

`src/smith_acp/shared/__init__.py`:
```python
```

`src/smith_acp/shared/claude_md.py`:
```python
"""Walk a worktree → target hierarchy collecting CLAUDE.md + CLAUDE.local.md.

Worker system prompts concatenate the result. The walk is deliberately
bounded:
  - Starts at `target_repo` (no ascent above it — home-level CLAUDE.md
    is operator preference, not project context)
  - Ends at `worktree` (most-specific override layer)
  - At each level, loads `CLAUDE.md` first (less specific) then
    `CLAUDE.local.md` (gitignored override)
"""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict


class ClaudeMdSource(BaseModel):
    """One CLAUDE.md (or CLAUDE.local.md) file in the loaded hierarchy."""
    model_config = ConfigDict(frozen=True)

    path: Path
    content: str
    is_local: bool


class ClaudeMdContext(BaseModel):
    """The full concatenated hierarchy ready to inject into a worker's system prompt."""
    model_config = ConfigDict(frozen=True)

    sources: list[ClaudeMdSource]
    rendered: str


def load_claude_md_hierarchy(*, worktree: Path, target_repo: Path) -> ClaudeMdContext:
    """Walk target_repo → worktree, returning the loaded hierarchy.

    Raises ValueError if `worktree` is not a descendant of `target_repo`.
    """
    worktree_resolved = worktree.resolve()
    target_resolved = target_repo.resolve()

    if worktree_resolved != target_resolved:
        try:
            worktree_resolved.relative_to(target_resolved)
        except ValueError as e:
            raise ValueError(
                f"worktree {worktree_resolved} is not a descendant of {target_resolved}"
            ) from e

    # Build the chain of directories from target_repo down to worktree.
    chain: list[Path] = [target_resolved]
    if worktree_resolved != target_resolved:
        relative = worktree_resolved.relative_to(target_resolved)
        cursor = target_resolved
        for part in relative.parts:
            cursor = cursor / part
            chain.append(cursor)

    sources: list[ClaudeMdSource] = []
    for directory in chain:
        for filename, is_local in (("CLAUDE.md", False), ("CLAUDE.local.md", True)):
            candidate = directory / filename
            if candidate.exists() and candidate.is_file():
                sources.append(ClaudeMdSource(
                    path=candidate,
                    content=candidate.read_text(),
                    is_local=is_local,
                ))

    rendered = "\n\n".join(s.content for s in sources)
    return ClaudeMdContext(sources=sources, rendered=rendered)
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/shared/test_claude_md.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Run pyright + ruff**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues.

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/shared/__init__.py src/smith_acp/shared/claude_md.py tests/shared/__init__.py tests/shared/test_claude_md.py
git commit -m "Phase 1: CLAUDE.md hierarchy walker

target_repo → worktree, picking up CLAUDE.md and CLAUDE.local.md at
every level. Refuses to ascend above target_repo (no home-level
inheritance). Returns a frozen pydantic context that worker prompt
builders consume.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 15: LlmClient Protocol + FakeLlmClient + FakeSkillRunner

**Files:**
- Create: `src/smith_acp/shared/llm.py`
- Create: `tests/shared/test_llm.py`

- [ ] **Step 1: Write the failing test**

`tests/shared/test_llm.py`:
```python
"""Tests for the LlmClient Protocol and the FakeLlmClient / FakeSkillRunner."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from smith_acp.shared.llm import FakeLlmClient, FakeSkillRunner, LlmCallRecord


class ExampleOutput(BaseModel):
    summary: str
    confidence: int


class TestFakeLlmClient:
    @pytest.mark.asyncio
    async def test_returns_canned_response(self) -> None:
        canned = ExampleOutput(summary="x", confidence=90)
        client = FakeLlmClient(call_script=[("review this spec", canned)])
        result = await client.call(
            system="you are anderson",
            user="review this spec at docs/spec.md",
            output_type=ExampleOutput,
        )
        assert result == canned

    @pytest.mark.asyncio
    async def test_prompt_fragment_must_match(self) -> None:
        client = FakeLlmClient(call_script=[("expected fragment", ExampleOutput(summary="x", confidence=90))])
        with pytest.raises(AssertionError, match="prompt mismatch"):
            await client.call(
                system="x",
                user="completely different prompt",
                output_type=ExampleOutput,
            )

    @pytest.mark.asyncio
    async def test_output_type_must_match(self) -> None:
        class WrongOutput(BaseModel):
            other: str

        client = FakeLlmClient(call_script=[("review", ExampleOutput(summary="x", confidence=90))])
        with pytest.raises(AssertionError, match="output type mismatch"):
            await client.call(system="x", user="review", output_type=WrongOutput)

    @pytest.mark.asyncio
    async def test_unscripted_call_raises(self) -> None:
        client = FakeLlmClient(call_script=[])
        with pytest.raises(AssertionError, match="unexpected call"):
            await client.call(system="x", user="anything", output_type=ExampleOutput)

    @pytest.mark.asyncio
    async def test_records_calls(self) -> None:
        client = FakeLlmClient(call_script=[
            ("first", ExampleOutput(summary="a", confidence=90)),
            ("second", ExampleOutput(summary="b", confidence=85)),
        ])
        await client.call(system="s1", user="first call", output_type=ExampleOutput)
        await client.call(system="s2", user="second call", output_type=ExampleOutput)
        assert len(client.calls) == 2
        assert isinstance(client.calls[0], LlmCallRecord)
        assert client.calls[0].user == "first call"
        assert client.calls[1].user == "second call"


class TestFakeSkillRunner:
    @pytest.mark.asyncio
    async def test_returns_canned_artifact_path(self, tmp_path: Path) -> None:
        artifact = tmp_path / "spec.md"
        artifact.write_text("spec content")
        runner = FakeSkillRunner(script=[("superpowers:brainstorming", artifact)])
        result = await runner.invoke_skill(
            name="superpowers:brainstorming",
            input={"brief": "do thing"},
        )
        assert result == artifact

    @pytest.mark.asyncio
    async def test_unknown_skill_raises(self, tmp_path: Path) -> None:
        runner = FakeSkillRunner(script=[("superpowers:brainstorming", tmp_path / "x.md")])
        with pytest.raises(AssertionError, match="unexpected skill"):
            await runner.invoke_skill(name="other:skill", input={})

    @pytest.mark.asyncio
    async def test_records_invocations(self, tmp_path: Path) -> None:
        runner = FakeSkillRunner(script=[
            ("superpowers:brainstorming", tmp_path / "a.md"),
            ("superpowers:writing-plans", tmp_path / "b.md"),
        ])
        await runner.invoke_skill(name="superpowers:brainstorming", input={"x": 1})
        await runner.invoke_skill(name="superpowers:writing-plans", input={"y": 2})
        assert len(runner.invocations) == 2
        assert runner.invocations[0].name == "superpowers:brainstorming"
        assert runner.invocations[1].input == {"y": 2}
```

- [ ] **Step 2: Run test to verify it fails**

```bash
uv run pytest tests/shared/test_llm.py -v
```
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write the implementation**

`src/smith_acp/shared/llm.py`:
```python
"""LlmClient Protocol + test fakes.

Production implementation (AnthropicLlmClient wrapping the Claude
Agent SDK) lands in Phase 2 when we first need real LLM calls.
This module currently provides:
  - LlmClient Protocol — the type workers depend on
  - FakeLlmClient — test double, returns canned typed responses
  - FakeSkillRunner — test double for skill invocations
  - LlmCallRecord / SkillInvocationRecord — recorded calls for
    assertions in tests
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T", bound=BaseModel)


class LlmCallRecord(BaseModel):
    """Captured details of one LlmClient.call() invocation, for test assertions."""
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    system: str
    user: str
    output_type_name: str   # store the name, not the type object


class SkillInvocationRecord(BaseModel):
    """Captured details of one skill invocation, for test assertions."""
    model_config = ConfigDict(frozen=True)

    name: str
    input: dict[str, Any]


class LlmClient(Protocol):
    """Worker-facing LLM interface. Workers depend on this Protocol, not a concrete class.

    Two methods cover everything workers need:
      - .call() for typed structured-output LLM calls
      - .invoke_skill() for delegating to a superpowers skill via the
        Agent SDK plugin loader
    """

    async def call(
        self,
        *,
        system: str,
        user: str,
        output_type: type[T],
    ) -> T: ...

    async def invoke_skill(
        self,
        *,
        name: str,
        input: dict[str, Any],
    ) -> Path: ...


class FakeLlmClient:
    """Test double — returns canned responses from a scripted list.

    Each entry in `call_script` is `(prompt_fragment, response)`. On each
    .call(), the next entry is popped; the test asserts that the prompt's
    `user` arg contains the fragment, and the canned response is returned.
    """

    def __init__(self, call_script: list[tuple[str, BaseModel]]) -> None:
        self._call_queue: list[tuple[str, BaseModel]] = list(call_script)
        self.calls: list[LlmCallRecord] = []

    async def call(
        self,
        *,
        system: str,
        user: str,
        output_type: type[T],
    ) -> T:
        assert self._call_queue, f"unexpected call (script exhausted): user={user[:200]!r}"
        expected_fragment, response = self._call_queue.pop(0)
        assert expected_fragment in user, (
            f"prompt mismatch: expected fragment {expected_fragment!r} not found in user={user[:300]!r}"
        )
        assert isinstance(response, output_type), (
            f"output type mismatch: scripted response is {type(response).__name__}, "
            f"caller asked for {output_type.__name__}"
        )
        self.calls.append(LlmCallRecord(
            system=system,
            user=user,
            output_type_name=output_type.__name__,
        ))
        return response

    async def invoke_skill(self, *, name: str, input: dict[str, Any]) -> Path:
        raise AssertionError(
            "FakeLlmClient does not implement invoke_skill; use FakeSkillRunner separately"
        )


class FakeSkillRunner:
    """Test double for skill invocations.

    Each entry in `script` is `(expected_skill_name, canned_artifact_path)`.
    On .invoke_skill(), the next entry is popped; the test asserts the
    requested skill matches; the canned artifact path is returned.
    """

    def __init__(self, script: list[tuple[str, Path]]) -> None:
        self._queue: list[tuple[str, Path]] = list(script)
        self.invocations: list[SkillInvocationRecord] = []

    async def invoke_skill(self, *, name: str, input: dict[str, Any]) -> Path:
        assert self._queue, f"unexpected skill invocation (script exhausted): {name!r}"
        expected_name, artifact_path = self._queue.pop(0)
        assert expected_name == name, (
            f"unexpected skill: expected {expected_name!r}, got {name!r}"
        )
        self.invocations.append(SkillInvocationRecord(name=name, input=input))
        return artifact_path
```

- [ ] **Step 4: Run test to verify it passes**

```bash
uv run pytest tests/shared/test_llm.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Run pyright + ruff**

```bash
uv run pyright
uv run ruff check
```
Expected: 0 issues.

- [ ] **Step 6: Run the full test suite to confirm everything's green together**

```bash
uv run pytest -v
```
Expected: every test from every module PASSES.

- [ ] **Step 7: Final toolchain sweep**

```bash
uv run pyright
uv run ruff check
uv run ruff format --check
```
Expected: 0 issues from each.

- [ ] **Step 8: Commit**

```bash
git add src/smith_acp/shared/llm.py tests/shared/test_llm.py
git commit -m "Phase 1: LlmClient Protocol + FakeLlmClient + FakeSkillRunner

Worker-facing LLM interface as a Protocol — workers depend on the
abstraction, production wires AnthropicLlmClient in Phase 2, tests
inject the fakes here. FakeLlmClient asserts on both prompt fragments
AND output types: a worker calling with the wrong output_type fails
the test loudly. FakeSkillRunner records (name, input) for assertion.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Self-review notes

I checked this plan against the spec and the writing-plans skill's checklist:

**Spec coverage**:
- ACP envelopes / domain messages → Tasks 3, 4, 5
- State types (WatchdogConfig, ActiveSmiths, PrFixRound, MonitorCadence, MonitorThreadCache, Notification) → Tasks 6, 7, 8
- StateStore atomic I/O → Task 9
- Policy decision union (Skip/Dispatch/Escalate) → Task 10
- `evaluate_jira_candidates`, `evaluate_pr_comments`, `apply_fixer_outcome` → Tasks 11, 12, 13
- CLAUDE.md hierarchy walker → Task 14
- LlmClient Protocol + FakeLlmClient + FakeSkillRunner → Task 15

What's deliberately NOT in this plan (lives in Phase 2's plan):
- AnthropicLlmClient (production LLM client)
- `acp-sdk` server / daemon process
- Worker subprocess spawn plumbing
- CLI commands beyond `smith --help`

**Placeholder scan**: every step has actual code or actual command. No "TBD" / "TODO" / "implement later" anywhere. Field constraints are concrete (`ge=1`, `le=10`, etc.). Error messages are spelled out.

**Type consistency**: types referenced in later tasks match earlier definitions —
- `ImplementTicketInput` defined in Task 3, used in Task 10 (Dispatch.worker_input) and Task 11 (_build_impl_input).
- `FixPrRoundInput` defined in Task 3, used in Tasks 10 + 12.
- `ActiveSmiths` defined in Task 7, used in Tasks 11 + 12.
- `WatchdogConfig` defined in Task 6, used everywhere.
- `PrFixRound` defined in Task 8, used in Tasks 9 + 12 + 13.
- `FixerOutcome` defined in Task 5, used in Task 13.

**Out of scope flagged for follow-up plans**:
- `AnthropicLlmClient` (uses claude-agent-sdk — Phase 2)
- ACP server hosting (Phase 2)
- Worker subprocess lifecycle (Phase 2)
- Real CLI commands (Phase 2 onward)
