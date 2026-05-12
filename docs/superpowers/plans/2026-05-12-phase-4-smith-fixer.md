# Phase 4 — smith-fixer Worker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Implement the `smith_fixer_run` worker — handles one round of PR review feedback. Takes review threads, triages each via LLM, validates dismissals with Anderson, applies fixes (stubbed), and emits the 4-way outcome (converged/continuing/stuck/degenerate).

**Architecture:** Single `smith_fixer_run(input, llm, threads, anderson_factory, fix_applier, pusher) -> FixerOutcome` entry. Dependencies injected as Protocols so tests use fakes throughout. Real code-edit/quality-check/push live behind Protocol stubs that ship `NotImplementedError`-style behaviour; production wiring lands in Phase 4.x along with the real ThreadFetcher.

**No external services in tests** — every dependency (LlmClient, AndersonFactory, ThreadFetcher, FixApplier, GitPusher) is Protocol-injected. No real github API, no real `gh`, no real subprocess git push, no real Anthropic API.

---

## What's in Phase 4 vs deferred to Phase 4.x

**In Phase 4 (this plan):**
- `ReviewThread` typed input (one thread to triage)
- Triage classifier (LLM call: thread → "fix" / "dismiss-not-applicable" / "dismiss-not-worth-it")
- Anderson dismissal validation (invoke anderson_run with `TriageInput`)
- Outcome matrix logic (4-way pattern match)
- Convergence summary rendering (string only — actually posting it is Phase 4.x)
- Top-level `smith_fixer_run` orchestrator
- Integration test with FakeWorkerSpawner registering `smith_fixer_run`

**Deferred to Phase 4.x** (Protocol-injected so dependencies are typed):
- `ThreadFetcher` production impl (gh GraphQL → list of ReviewThreads)
- `FixApplier` production impl (claude-agent-sdk edit calls + quality-check.sh subprocess)
- `GitPusher` production impl (subprocess git push)
- `SummaryCommentPoster` (gh pr comment)
- `pr_comments_reset` invocation
- Real ResolveThread call after each dismissal

The Phase 4 deliverable is the *orchestrator* — production wiring of these Protocols is mechanical.

---

## File structure

| File | Responsibility |
|---|---|
| `src/smith_acp/services/smith_fixer/__init__.py` | Package marker |
| `src/smith_acp/services/smith_fixer/review_thread.py` | `ReviewThread` pydantic model |
| `src/smith_acp/services/smith_fixer/triage_classifier.py` | LLM-classify one thread → action |
| `src/smith_acp/services/smith_fixer/anderson_factory.py` | `AndersonFactory` Protocol (callable: TriageInput → TriageDecision) + `FakeAndersonFactory` |
| `src/smith_acp/services/smith_fixer/fix_applier.py` | `FixApplier` Protocol + `FakeFixApplier` |
| `src/smith_acp/services/smith_fixer/git_pusher.py` | `GitPusher` Protocol + `FakeGitPusher` |
| `src/smith_acp/services/smith_fixer/outcome.py` | 4-way `decide_outcome(fix_count, dismiss_count, push_succeeded) -> result` |
| `src/smith_acp/services/smith_fixer/convergence_summary.py` | `render_convergence_summary` (string render) |
| `src/smith_acp/services/smith_fixer/run.py` | `smith_fixer_run` top-level orchestrator |

Plus tests under `tests/services/smith_fixer/`.

---

### Task 1: ReviewThread typed model

One typed envelope for the threads the fixer processes. Fetched in production from gh GraphQL; in tests, constructed directly.

- [ ] **Files**: `src/smith_acp/services/smith_fixer/__init__.py` (empty), `src/smith_acp/services/smith_fixer/review_thread.py`, `tests/services/smith_fixer/__init__.py` (empty), `tests/services/smith_fixer/test_review_thread.py`

- [ ] **Test**:
```python
"""Tests for ReviewThread."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from smith_acp.services.smith_fixer.review_thread import ReviewThread


class TestReviewThread:
    def test_basic(self) -> None:
        t = ReviewThread(
            thread_id="PRRT_abc",
            path="src/foo.kt",
            line=42,
            body="Null check missing here",
            author="alice",
        )
        assert t.thread_id == "PRRT_abc"
        assert t.line == 42

    def test_optional_line(self) -> None:
        # Some review threads aren't tied to a specific line (e.g. file-level)
        t = ReviewThread(
            thread_id="PRRT_x",
            path="src/foo.kt",
            line=None,
            body="x",
            author="alice",
        )
        assert t.line is None

    def test_thread_id_required(self) -> None:
        with pytest.raises(ValidationError):
            ReviewThread(   # type: ignore[call-arg]
                path="src/foo.kt",
                line=1,
                body="x",
                author="a",
            )

    def test_extra_field_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            ReviewThread.model_validate({
                "thread_id": "x", "path": "x", "line": 1, "body": "x", "author": "a",
                "extra": "no",
            })
```

- [ ] **Source**:
```python
"""ReviewThread — one unresolved PR review thread the fixer triages."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ReviewThread(BaseModel):
    """One unresolved review thread on a PR.

    Fetched in production from gh GraphQL (Phase 4.x). For Phase 4
    these are constructed directly in tests; the worker only depends
    on this typed shape.
    """
    model_config = ConfigDict(frozen=True, extra="forbid")

    thread_id: str = Field(..., min_length=1)
    path: str = Field(..., min_length=1)
    line: int | None = None
    body: str = Field(..., min_length=1)
    author: str = Field(..., min_length=1)
```

- [ ] **Verify + commit**:
```bash
git add src/smith_acp/services/smith_fixer/__init__.py src/smith_acp/services/smith_fixer/review_thread.py tests/services/smith_fixer/__init__.py tests/services/smith_fixer/test_review_thread.py
git commit -m "Phase 4: ReviewThread — typed model for PR review threads

One frozen pydantic model representing one unresolved review thread.
Production fetches these via gh GraphQL (Phase 4.x); the fixer
worker only depends on this shape.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: AndersonFactory Protocol + FakeAndersonFactory

Smith-fixer needs to invoke Anderson to validate dismissals. Production wires this to the daemon's worker-spawn mechanism; tests inject a fake.

- [ ] **Files**: `src/smith_acp/services/smith_fixer/anderson_factory.py`, `tests/services/smith_fixer/test_anderson_factory.py`

- [ ] **Test**:
```python
"""Tests for AndersonFactory + FakeAndersonFactory."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import TriageDecision, TriageInput
from smith_acp.services.smith_fixer.anderson_factory import (
    AndersonFactory,
    FakeAndersonFactory,
)


class TestFakeAndersonFactory:
    @pytest.mark.asyncio
    async def test_returns_canned_decision(self) -> None:
        factory = FakeAndersonFactory()
        factory.register_decision(
            thread_id="PRRT_x",
            decision=TriageDecision(mode="triage", decision="drop", reason="approved"),
        )

        result = await factory.invoke(TriageInput(
            mode="triage",
            thread_id="PRRT_x",
            finding_summary="x",
            proposed_action="dismiss-not-applicable",
            smith_reasoning="y",
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
        ))
        assert result.decision == "drop"

    @pytest.mark.asyncio
    async def test_default_decision_is_hold(self) -> None:
        """If no decision is pre-registered for a thread, default to hold (safety)."""
        factory = FakeAndersonFactory()
        result = await factory.invoke(TriageInput(
            mode="triage",
            thread_id="PRRT_unregistered",
            finding_summary="x",
            proposed_action="dismiss-not-applicable",
            smith_reasoning="y",
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
        ))
        assert result.decision == "hold"

    @pytest.mark.asyncio
    async def test_records_calls(self) -> None:
        factory = FakeAndersonFactory()
        await factory.invoke(TriageInput(
            mode="triage",
            thread_id="PRRT_x",
            finding_summary="x",
            proposed_action="dismiss-not-applicable",
            smith_reasoning="y",
            target_repo=Path("/r"),
            worktree=Path("/r/wt"),
        ))
        assert len(factory.calls) == 1
        assert factory.calls[0].thread_id == "PRRT_x"

    def test_protocol_check(self) -> None:
        f: AndersonFactory = FakeAndersonFactory()
        assert f is not None
```

- [ ] **Source**:
```python
"""AndersonFactory — abstraction over how smith-fixer invokes Anderson for triage.

Production: wraps the daemon's worker-spawn mechanism. Tests inject
FakeAndersonFactory with pre-registered decisions per thread_id.
"""
from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict

from smith_acp.protocol import TriageDecision, TriageInput


class AndersonFactory(Protocol):
    """Callable surface smith-fixer depends on for triage validation."""

    async def invoke(self, input: TriageInput) -> TriageDecision: ...


class _RecordedCall(BaseModel):
    model_config = ConfigDict(frozen=True)
    thread_id: str
    proposed_action: str


class FakeAndersonFactory:
    """Test double. Pre-register decisions per thread_id; defaults to hold."""

    def __init__(self) -> None:
        self._decisions: dict[str, TriageDecision] = {}
        self.calls: list[_RecordedCall] = []

    def register_decision(self, *, thread_id: str, decision: TriageDecision) -> None:
        self._decisions[thread_id] = decision

    async def invoke(self, input: TriageInput) -> TriageDecision:
        self.calls.append(_RecordedCall(
            thread_id=input.thread_id,
            proposed_action=input.proposed_action,
        ))
        if input.thread_id in self._decisions:
            return self._decisions[input.thread_id]
        return TriageDecision(
            mode="triage",
            decision="hold",
            reason="FakeAndersonFactory: no decision registered; defaulting to hold",
        )
```

- [ ] **Verify + commit**.

---

### Task 3: FixApplier Protocol + FakeFixApplier

Applying a fix means editing code + running quality-check. Phase 4 has a Protocol stub; production wiring is Phase 4.x.

- [ ] **Files**: `src/smith_acp/services/smith_fixer/fix_applier.py`, `tests/services/smith_fixer/test_fix_applier.py`

- [ ] **Test**:
```python
"""Tests for FixApplier + FakeFixApplier."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_fixer.fix_applier import (
    FakeFixApplier,
    FixApplier,
    FixOutcome,
)
from smith_acp.services.smith_fixer.review_thread import ReviewThread


class TestFakeFixApplier:
    @pytest.mark.asyncio
    async def test_returns_canned_outcome(self) -> None:
        applier = FakeFixApplier()
        applier.register_outcome(
            thread_id="PRRT_x",
            outcome=FixOutcome(success=True, quality_check_passed=True),
        )
        thread = ReviewThread(
            thread_id="PRRT_x", path="src/foo.kt", line=42,
            body="x", author="alice",
        )
        result = await applier.apply(thread=thread, worktree=Path("/r"))
        assert result.success is True

    @pytest.mark.asyncio
    async def test_default_outcome_is_success(self) -> None:
        applier = FakeFixApplier()
        thread = ReviewThread(
            thread_id="PRRT_unregistered", path="src/foo.kt", line=1,
            body="x", author="a",
        )
        result = await applier.apply(thread=thread, worktree=Path("/r"))
        assert result.success is True
        assert result.quality_check_passed is True

    def test_protocol_check(self) -> None:
        a: FixApplier = FakeFixApplier()
        assert a is not None
```

- [ ] **Source**:
```python
"""FixApplier — abstraction over how smith-fixer applies a code edit.

Production (Phase 4.x): wraps claude-agent-sdk to make the actual edit,
then runs quality-check.sh via subprocess. Tests inject FakeFixApplier
with pre-registered outcomes per thread_id.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from smith_acp.services.smith_fixer.review_thread import ReviewThread


class FixOutcome(BaseModel):
    """The result of attempting to apply a fix to one thread."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    success: bool
    quality_check_passed: bool
    error_message: str | None = None


class FixApplier(Protocol):
    """Apply a code edit + run quality check for one finding."""

    async def apply(
        self,
        *,
        thread: ReviewThread,
        worktree: Path,
    ) -> FixOutcome: ...


class FakeFixApplier:
    """Test double. Pre-register outcomes per thread_id; defaults to success."""

    def __init__(self) -> None:
        self._outcomes: dict[str, FixOutcome] = {}

    def register_outcome(self, *, thread_id: str, outcome: FixOutcome) -> None:
        self._outcomes[thread_id] = outcome

    async def apply(
        self,
        *,
        thread: ReviewThread,
        worktree: Path,  # noqa: ARG002 — accepted for Protocol parity, unused in fake
    ) -> FixOutcome:
        if thread.thread_id in self._outcomes:
            return self._outcomes[thread.thread_id]
        return FixOutcome(success=True, quality_check_passed=True)
```

- [ ] **Verify + commit**.

---

### Task 4: GitPusher Protocol + FakeGitPusher

- [ ] **Files**: `src/smith_acp/services/smith_fixer/git_pusher.py`, `tests/services/smith_fixer/test_git_pusher.py`

- [ ] **Test**:
```python
"""Tests for GitPusher + FakeGitPusher."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_fixer.git_pusher import (
    FakeGitPusher,
    GitPusher,
    PushOutcome,
)


class TestFakeGitPusher:
    @pytest.mark.asyncio
    async def test_default_succeeds(self) -> None:
        pusher = FakeGitPusher()
        result = await pusher.push(worktree=Path("/r"), branch="task/x")
        assert result.success is True
        assert result.commits_pushed >= 0

    @pytest.mark.asyncio
    async def test_configurable_failure(self) -> None:
        pusher = FakeGitPusher()
        pusher.fail_next("network blip")
        result = await pusher.push(worktree=Path("/r"), branch="task/x")
        assert result.success is False
        assert result.error_message == "network blip"

    @pytest.mark.asyncio
    async def test_records_calls(self) -> None:
        pusher = FakeGitPusher()
        await pusher.push(worktree=Path("/r1"), branch="task/a")
        await pusher.push(worktree=Path("/r2"), branch="task/b")
        assert len(pusher.calls) == 2
        assert pusher.calls[0].branch == "task/a"

    def test_protocol_check(self) -> None:
        p: GitPusher = FakeGitPusher()
        assert p is not None
```

- [ ] **Source**:
```python
"""GitPusher — abstraction over `git push`.

Production (Phase 4.x): subprocess `git push`. Tests inject FakeGitPusher.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict


class PushOutcome(BaseModel):
    """Result of attempting to push the branch."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    success: bool
    commits_pushed: int = 0
    error_message: str | None = None


class GitPusher(Protocol):
    async def push(self, *, worktree: Path, branch: str) -> PushOutcome: ...


class _PushCall(BaseModel):
    model_config = ConfigDict(frozen=True)
    worktree: Path
    branch: str


class FakeGitPusher:
    """Test double. Defaults to success; can be configured to fail next call."""

    def __init__(self) -> None:
        self._next_failure: str | None = None
        self.calls: list[_PushCall] = []

    def fail_next(self, error_message: str) -> None:
        """The next .push() will return PushOutcome(success=False, ...)."""
        self._next_failure = error_message

    async def push(self, *, worktree: Path, branch: str) -> PushOutcome:
        self.calls.append(_PushCall(worktree=worktree, branch=branch))
        if self._next_failure is not None:
            msg = self._next_failure
            self._next_failure = None
            return PushOutcome(success=False, error_message=msg)
        return PushOutcome(success=True, commits_pushed=1)
```

- [ ] **Verify + commit**.

---

### Task 5: Triage classifier (LLM call: thread → action)

Given a ReviewThread, the LLM classifies it as `fix` / `dismiss-not-applicable` / `dismiss-not-worth-it`, with reasoning.

- [ ] **Files**: `src/smith_acp/services/smith_fixer/triage_classifier.py`, `tests/services/smith_fixer/test_triage_classifier.py`

- [ ] **Test**:
```python
"""Tests for the triage classifier."""
from __future__ import annotations

import pytest
from pydantic import BaseModel

from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.services.smith_fixer.triage_classifier import (
    TriageAction,
    classify_thread,
)
from smith_acp.shared import FakeLlmClient


class TestClassifyThread:
    @pytest.mark.asyncio
    async def test_returns_fix(self) -> None:
        from smith_acp.services.smith_fixer.triage_classifier import (
            _RawClassification,  # pyright: ignore[reportPrivateUsage]
        )
        thread = ReviewThread(
            thread_id="PRRT_x", path="src/foo.kt", line=42,
            body="Real bug here", author="alice",
        )
        llm = FakeLlmClient(call_script=[
            ("classify", _RawClassification(
                action="fix", reasoning="actual bug",
            )),
        ])
        result = await classify_thread(thread=thread, llm=llm)
        assert result.action == "fix"
        assert result.reasoning == "actual bug"

    @pytest.mark.asyncio
    async def test_returns_dismiss_not_applicable(self) -> None:
        from smith_acp.services.smith_fixer.triage_classifier import (
            _RawClassification,  # pyright: ignore[reportPrivateUsage]
        )
        thread = ReviewThread(
            thread_id="PRRT_x", path="src/foo.kt", line=42,
            body="Add tests for a file we didn't touch", author="alice",
        )
        llm = FakeLlmClient(call_script=[
            ("classify", _RawClassification(
                action="dismiss-not-applicable",
                reasoning="this PR doesn't touch that file",
            )),
        ])
        result = await classify_thread(thread=thread, llm=llm)
        assert result.action == "dismiss-not-applicable"

    @pytest.mark.asyncio
    async def test_invalid_action_falls_back_to_fix(self) -> None:
        """Default-to-fix on garbage: better to do the work than dismiss silently."""
        from smith_acp.services.smith_fixer.triage_classifier import (
            _RawClassification,  # pyright: ignore[reportPrivateUsage]
        )
        thread = ReviewThread(
            thread_id="PRRT_x", path="src/foo.kt", line=42,
            body="x", author="a",
        )
        llm = FakeLlmClient(call_script=[
            ("classify", _RawClassification(
                action="maybe",
                reasoning="ambiguous",
            )),
        ])
        result = await classify_thread(thread=thread, llm=llm)
        assert result.action == "fix"
        assert "ambiguous" in result.reasoning.lower() or "invalid" in result.reasoning.lower()
```

- [ ] **Source**:
```python
"""Triage classifier — LLM-decide whether to fix or dismiss one review thread.

Output is one of three actions:
  - fix: real issue worth changing code for
  - dismiss-not-applicable: misreads the code or refers to unrelated stuff
  - dismiss-not-worth-it: technically valid but the fix would regress code quality

Default-to-fix on invalid output: erring on doing the work is safer
than silently dismissing review feedback. Anderson's triage validation
will reject lazy dismissals separately.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.shared.llm_client import LlmClient


class _RawClassification(BaseModel):
    """Untyped action from the LLM; validated below."""
    action: str
    reasoning: str


class TriageAction(BaseModel):
    """Smith's typed classification of one thread."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    action: Literal["fix", "dismiss-not-applicable", "dismiss-not-worth-it"]
    reasoning: str


_VALID_ACTIONS = {"fix", "dismiss-not-applicable", "dismiss-not-worth-it"}


_CLASSIFY_SYSTEM_PROMPT = (
    "You are Smith, classifying one PR review thread. "
    "Decide ONE of three actions:\n"
    "- fix: real, applicable, worth changing code for\n"
    "- dismiss-not-applicable: misreads code or refers to unrelated work\n"
    "- dismiss-not-worth-it: technically valid but fix would regress idiomatic "
    "design, code size, or reader cognition\n\n"
    "Default to fix when in doubt. Be critical of suggestions, but err on the side "
    "of doing the work — Anderson validates dismissals separately."
)


async def classify_thread(
    *,
    thread: ReviewThread,
    llm: LlmClient,
) -> TriageAction:
    """Classify one thread via an LLM call."""
    user_prompt = (
        f"Thread on {thread.path}"
        f"{f':{thread.line}' if thread.line else ''} "
        f"from {thread.author}:\n\n"
        f"{thread.body}\n\n"
        "Classify (action + reasoning)."
    )
    raw = await llm.call(
        system=_CLASSIFY_SYSTEM_PROMPT + " classify",
        user=user_prompt,
        output_type=_RawClassification,
    )

    if raw.action in _VALID_ACTIONS:
        return TriageAction(
            action=raw.action,  # type: ignore[arg-type]
            reasoning=raw.reasoning,
        )

    return TriageAction(
        action="fix",
        reasoning=(
            f"LLM returned ambiguous/invalid action {raw.action!r}; "
            f"defaulting to fix. Original reasoning: {raw.reasoning}"
        ),
    )
```

- [ ] **Verify + commit**.

---

### Task 6: Outcome decision function

The 4-way outcome matrix as a pure function.

- [ ] **Files**: `src/smith_acp/services/smith_fixer/outcome.py`, `tests/services/smith_fixer/test_outcome.py`

- [ ] **Test**:
```python
"""Tests for decide_outcome — 4-way outcome matrix."""
from __future__ import annotations

from smith_acp.services.smith_fixer.outcome import decide_outcome


class TestDecideOutcome:
    def test_converged_no_fixes_some_dismissals(self) -> None:
        result = decide_outcome(fix_count=0, dismiss_count=3, push_succeeded=True)
        assert result == "converged"

    def test_continuing_fixes_pushed(self) -> None:
        result = decide_outcome(fix_count=2, dismiss_count=1, push_succeeded=True)
        assert result == "continuing"

    def test_stuck_fixes_failed_to_push(self) -> None:
        result = decide_outcome(fix_count=2, dismiss_count=1, push_succeeded=False)
        assert result == "stuck"

    def test_degenerate_no_findings(self) -> None:
        result = decide_outcome(fix_count=0, dismiss_count=0, push_succeeded=True)
        assert result == "degenerate"

    def test_degenerate_with_no_push(self) -> None:
        # No work done; push doesn't matter
        result = decide_outcome(fix_count=0, dismiss_count=0, push_succeeded=False)
        assert result == "degenerate"

    def test_converged_with_failed_push_ignored(self) -> None:
        # If nothing changed (fix_count=0), push status is irrelevant
        result = decide_outcome(fix_count=0, dismiss_count=2, push_succeeded=False)
        assert result == "converged"
```

- [ ] **Source**:
```python
"""decide_outcome — 4-way fixer outcome matrix.

| fix_count | push_succeeded     | dismiss_count | result      |
|-----------|--------------------|---------------|-------------|
| 0         | n/a                | > 0           | converged   |
| > 0       | true               | any           | continuing  |
| > 0       | false              | any           | stuck       |
| 0         | n/a                | 0             | degenerate  |
"""
from __future__ import annotations

from typing import Literal

FixerResult = Literal["converged", "continuing", "stuck", "degenerate"]


def decide_outcome(
    *,
    fix_count: int,
    dismiss_count: int,
    push_succeeded: bool,
) -> FixerResult:
    """Return the fixer's typed outcome result."""
    if fix_count == 0:
        if dismiss_count > 0:
            return "converged"
        return "degenerate"
    # fix_count > 0
    if push_succeeded:
        return "continuing"
    return "stuck"
```

- [ ] **Verify + commit**.

---

### Task 7: Convergence summary renderer

Pure function: format the summary comment for the PR.

- [ ] **Files**: `src/smith_acp/services/smith_fixer/convergence_summary.py`, `tests/services/smith_fixer/test_convergence_summary.py`

- [ ] **Test**:
```python
"""Tests for render_convergence_summary."""
from __future__ import annotations

from smith_acp.services.smith_fixer.convergence_summary import (
    render_convergence_summary,
)


class TestRenderConvergenceSummary:
    def test_includes_counts(self) -> None:
        text = render_convergence_summary(
            rounds=3,
            fix_total=4,
            dismiss_total=7,
        )
        assert "3 round" in text
        assert "4" in text
        assert "7" in text
        assert "converged" in text.lower() or "ready for human review" in text.lower()

    def test_singular_round_grammar(self) -> None:
        text = render_convergence_summary(
            rounds=1,
            fix_total=0,
            dismiss_total=2,
        )
        assert "1 round" in text
        # acceptable for it to be "1 round" or "1 round(s)"
```

- [ ] **Source**:
```python
"""Render the "fix loop converged" summary comment for a PR."""
from __future__ import annotations


def render_convergence_summary(
    *,
    rounds: int,
    fix_total: int,
    dismiss_total: int,
) -> str:
    """Format the PR comment text emitted at convergence."""
    return (
        f"Smith fix loop converged after {rounds} round(s).\n\n"
        f"- Findings fixed: {fix_total}\n"
        f"- Findings dismissed with reasoning: {dismiss_total} "
        f"(see resolved review threads for justifications)\n\n"
        "The current code reflects Smith's and Anderson's final position on this PR. "
        "Ready for human review."
    )
```

- [ ] **Verify + commit**.

---

### Task 8: smith_fixer_run — top-level orchestrator

Takes input + injected dependencies, runs one round, returns FixerOutcome.

- [ ] **Files**: `src/smith_acp/services/smith_fixer/run.py`, `tests/services/smith_fixer/test_run.py`

- [ ] **Test**:
```python
"""Tests for smith_fixer_run — top-level fixer orchestrator."""
from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from smith_acp.protocol import (
    FixPrRoundInput,
    FixerOutcome,
    TriageDecision,
)
from smith_acp.services.smith_fixer.anderson_factory import FakeAndersonFactory
from smith_acp.services.smith_fixer.fix_applier import FakeFixApplier, FixOutcome
from smith_acp.services.smith_fixer.git_pusher import FakeGitPusher
from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.services.smith_fixer.run import smith_fixer_run
from smith_acp.services.smith_fixer.triage_classifier import (
    _RawClassification,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.shared import FakeLlmClient


def _input(tmp_path: Path) -> FixPrRoundInput:
    return FixPrRoundInput(
        pr_number=891,
        branch="task/x",
        target_repo=tmp_path,
        worktree=tmp_path,
    )


def _thread(thread_id: str = "PRRT_x") -> ReviewThread:
    return ReviewThread(
        thread_id=thread_id,
        path="src/foo.kt",
        line=42,
        body="finding text",
        author="alice",
    )


class TestSmithFixerRun:
    @pytest.mark.asyncio
    async def test_no_threads_returns_degenerate(self, tmp_path: Path) -> None:
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[]),
            threads=[],
            anderson_factory=FakeAndersonFactory(),
            fix_applier=FakeFixApplier(),
            pusher=FakeGitPusher(),
        )
        assert isinstance(result, FixerOutcome)
        assert result.result == "degenerate"
        assert result.fix_count == 0
        assert result.dismiss_count == 0

    @pytest.mark.asyncio
    async def test_one_fix_returns_continuing(self, tmp_path: Path) -> None:
        thread = _thread("PRRT_fix")
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("classify", _RawClassification(action="fix", reasoning="real")),
            ]),
            threads=[thread],
            anderson_factory=FakeAndersonFactory(),
            fix_applier=FakeFixApplier(),
            pusher=FakeGitPusher(),
        )
        assert result.result == "continuing"
        assert result.fix_count == 1
        assert result.dismiss_count == 0

    @pytest.mark.asyncio
    async def test_one_dismissal_drop_returns_converged(self, tmp_path: Path) -> None:
        thread = _thread("PRRT_dismiss")
        anderson = FakeAndersonFactory()
        anderson.register_decision(
            thread_id="PRRT_dismiss",
            decision=TriageDecision(mode="triage", decision="drop", reason="ok"),
        )
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("classify", _RawClassification(
                    action="dismiss-not-applicable", reasoning="x",
                )),
            ]),
            threads=[thread],
            anderson_factory=anderson,
            fix_applier=FakeFixApplier(),
            pusher=FakeGitPusher(),
        )
        assert result.result == "converged"
        assert result.dismiss_count == 1
        assert result.fix_count == 0

    @pytest.mark.asyncio
    async def test_anderson_hold_converts_to_fix(self, tmp_path: Path) -> None:
        """If Anderson holds a dismissal, the thread is treated as a fix."""
        thread = _thread("PRRT_dismiss")
        anderson = FakeAndersonFactory()
        anderson.register_decision(
            thread_id="PRRT_dismiss",
            decision=TriageDecision(
                mode="triage", decision="hold", reason="Smith's reasoning wrong",
            ),
        )
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("classify", _RawClassification(
                    action="dismiss-not-applicable", reasoning="x",
                )),
            ]),
            threads=[thread],
            anderson_factory=anderson,
            fix_applier=FakeFixApplier(),
            pusher=FakeGitPusher(),
        )
        assert result.result == "continuing"
        assert result.fix_count == 1
        assert result.dismiss_count == 0

    @pytest.mark.asyncio
    async def test_anderson_escalate_records_escalation(self, tmp_path: Path) -> None:
        thread = _thread("PRRT_esc")
        anderson = FakeAndersonFactory()
        anderson.register_decision(
            thread_id="PRRT_esc",
            decision=TriageDecision(
                mode="triage", decision="escalate", reason="needs human",
            ),
        )
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("classify", _RawClassification(
                    action="dismiss-not-applicable", reasoning="x",
                )),
            ]),
            threads=[thread],
            anderson_factory=anderson,
            fix_applier=FakeFixApplier(),
            pusher=FakeGitPusher(),
        )
        # Escalations are recorded; the thread counts as dismiss for outcome math
        assert len(result.escalations) == 1
        assert result.escalations[0].thread_id == "PRRT_esc"
        assert result.dismiss_count == 1

    @pytest.mark.asyncio
    async def test_fix_with_failed_push_returns_stuck(self, tmp_path: Path) -> None:
        thread = _thread("PRRT_fix")
        pusher = FakeGitPusher()
        pusher.fail_next("network blip")
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("classify", _RawClassification(action="fix", reasoning="real")),
            ]),
            threads=[thread],
            anderson_factory=FakeAndersonFactory(),
            fix_applier=FakeFixApplier(),
            pusher=pusher,
        )
        assert result.result == "stuck"
        assert result.fix_count == 1
        assert "network blip" in (result.reason or "")

    @pytest.mark.asyncio
    async def test_fix_apply_failure_returns_stuck(self, tmp_path: Path) -> None:
        """If a fix can't be applied (quality check failed), the round is stuck."""
        thread = _thread("PRRT_fix")
        applier = FakeFixApplier()
        applier.register_outcome(
            thread_id="PRRT_fix",
            outcome=FixOutcome(
                success=False,
                quality_check_passed=False,
                error_message="quality check failed",
            ),
        )
        result = await smith_fixer_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(call_script=[
                ("classify", _RawClassification(action="fix", reasoning="real")),
            ]),
            threads=[thread],
            anderson_factory=FakeAndersonFactory(),
            fix_applier=applier,
            pusher=FakeGitPusher(),
        )
        assert result.result == "stuck"
        assert "quality check" in (result.reason or "").lower()
```

- [ ] **Source**:
```python
"""smith_fixer_run — top-level orchestrator for one fix round.

Workflow:
  1. For each thread: triage_classifier classifies action (fix / dismiss-*).
  2. For each dismissal proposal: invoke Anderson via anderson_factory.
     - drop → record as dismissal, count
     - hold → reclassify as fix
     - escalate → record escalation AND count as dismissal
  3. For each fix-class thread: fix_applier.apply().
     - on success: count fix
     - on failure: STUCK (early-return)
  4. If any fixes were applied: pusher.push().
     - on failure: STUCK
  5. decide_outcome(fix_count, dismiss_count, push_succeeded) → FixerOutcome

No I/O beyond what the injected dependencies do. Production wires the
Fake* implementations to real subprocess / gh / claude-agent-sdk in
Phase 4.x; Phase 4's responsibility ends at the orchestrator logic.
"""
from __future__ import annotations

from collections.abc import Sequence

from smith_acp.protocol import (
    FixPrRoundInput,
    FixerOutcome,
    ThreadEscalation,
    TriageInput,
)
from smith_acp.services.smith_fixer.anderson_factory import AndersonFactory
from smith_acp.services.smith_fixer.fix_applier import FixApplier
from smith_acp.services.smith_fixer.git_pusher import GitPusher
from smith_acp.services.smith_fixer.outcome import decide_outcome
from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.services.smith_fixer.triage_classifier import classify_thread
from smith_acp.shared.llm_client import LlmClient


async def smith_fixer_run(
    *,
    input: FixPrRoundInput,
    llm: LlmClient,
    threads: Sequence[ReviewThread],
    anderson_factory: AndersonFactory,
    fix_applier: FixApplier,
    pusher: GitPusher,
) -> FixerOutcome:
    """Run one fix round. Returns the typed outcome."""
    fix_count = 0
    dismiss_count = 0
    escalations: list[ThreadEscalation] = []

    threads_to_fix: list[ReviewThread] = []

    for thread in threads:
        classification = await classify_thread(thread=thread, llm=llm)

        if classification.action == "fix":
            threads_to_fix.append(thread)
            continue

        # action is one of the dismissal variants — validate with Anderson
        anderson_decision = await anderson_factory.invoke(TriageInput(
            mode="triage",
            thread_id=thread.thread_id,
            finding_summary=thread.body[:200],
            proposed_action=classification.action,
            smith_reasoning=classification.reasoning,
            target_repo=input.target_repo,
            worktree=input.worktree,
        ))

        match anderson_decision.decision:
            case "drop":
                dismiss_count += 1
            case "hold":
                # Anderson rejects the dismissal — Smith must fix
                threads_to_fix.append(thread)
            case "escalate":
                dismiss_count += 1
                escalations.append(ThreadEscalation(
                    thread_id=thread.thread_id,
                    reason=anderson_decision.reason,
                ))

    # Apply fixes
    for thread in threads_to_fix:
        outcome = await fix_applier.apply(thread=thread, worktree=input.worktree)
        if not outcome.success:
            return FixerOutcome(
                result="stuck",
                reason=outcome.error_message or "fix application failed",
                fix_count=fix_count,
                dismiss_count=dismiss_count,
                escalations=escalations,
            )
        fix_count += 1

    # Push if any fixes were applied
    push_succeeded = True
    push_error: str | None = None
    if fix_count > 0:
        push_outcome = await pusher.push(worktree=input.worktree, branch=input.branch)
        push_succeeded = push_outcome.success
        push_error = push_outcome.error_message

    result = decide_outcome(
        fix_count=fix_count,
        dismiss_count=dismiss_count,
        push_succeeded=push_succeeded,
    )

    reason: str | None = None
    if result == "stuck":
        reason = push_error or "push failed"

    return FixerOutcome(
        result=result,
        reason=reason,
        fix_count=fix_count,
        dismiss_count=dismiss_count,
        escalations=escalations,
    )
```

- [ ] **Verify + commit**.

---

### Task 9: Re-export from services + integration test

- [ ] Modify `src/smith_acp/services/__init__.py` to also re-export `smith_fixer_run`.
- [ ] Add `tests/services/test_smith_fixer_integration.py` smoke test importing both `anderson_run` and `smith_fixer_run` from the package and verifying they coexist.
- [ ] Commit.

---

## Self-review

**Spec coverage**: Phase 4 from the spec is "smith-fixer worker (~2 days). Single round, no multi-gate sequencing." Tasks 1-8 cover the orchestration; Task 9 wires into the package. The actual code-editing, real Anderson invocation via subprocess, and real git push are Protocol-stubbed for Phase 4.x.

**No external services**: every dependency (LlmClient, AndersonFactory, FixApplier, GitPusher) is injected via Protocol. Tests use only the Fake variants. No real Anthropic API, no real gh, no real git push, no real claude-agent-sdk subprocess.

**Type discipline**: pydantic v2 for every data type; Protocol for every dependency; Literal-typed result enums; pyright strict throughout.
