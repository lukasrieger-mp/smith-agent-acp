# Phase 4.5 — smith-fixer + Anderson Holistic Redesign

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Replace the per-thread dispatch architecture (Smith) and per-dismissal Anderson loop (which was the same anti-pattern at Anderson's layer) with holistic agent sessions. Every Anderson invocation — spec review, plan review, diff review, AND fixer review — runs as a full agentic session with maximum tool/skill freedom. Every Smith fixer invocation does the same. Cap arithmetic, outcome accounting, push/quality-check decisions stay in code.

**Architectural principle (reaffirmed):**

| What | Where | Why |
|---|---|---|
| Contracts (round caps, outcome enum, push decision, escalation triggers, state) | Code | Drift-proof |
| Judgment (which edit to make, holistic refactor, validating reasoning across threads) | Agent | This is what the agent is for; constraining it makes it dumber, not safer |

The previous design constrained both. This phase removes the over-constraint.

**Maximum agent freedom for sessions:** `run_agentic_session` defaults to "every tool Claude Code ships with + every installed plugin." The system prompt provides STRONG RECOMMENDATIONS for skills/approaches but never restricts. Pattern: `"STRONGLY RECOMMENDED: use superpowers:X. You may also use any other skill or tool that helps."`

---

## What's in Phase 4.5

**Architectural changes:**
1. New `LlmClient.run_agentic_session(*, system, user, cwd, output_type) -> T` — agentic session with full tool/plugin access, returns typed final JSON.
2. New holistic types: `PrReviewReport` (Smith's per-thread decisions + edits), `FixerReviewInput`/`FixerReviewOutput` (Anderson's holistic validation), `ThreadOutcome`, `ThreadValidation`.
3. **All four Anderson modes upgrade to `run_agentic_session`**: spec, plan, diff, and fixer-review. The agent reads files, runs git, greps the codebase, invokes any skill it wants. No more pre-fetched diff text or pre-read artifacts.
4. Anderson gains the `fixer-review` mode. The old `triage` mode (per-dismissal) is deleted.
5. smith_fixer_run is rewritten: one Smith session → one Anderson session → optional second Smith session for Anderson-overruled dismissals → quality check → push → typed outcome.
6. `QualityChecker` Protocol + `FakeQualityChecker` + `SubprocessQualityChecker` (replaces what was buried inside `SubprocessFixApplier`).

**Code removed:**
- `FixApplier` Protocol + `FakeFixApplier` + `SubprocessFixApplier` (Phase 8b T5)
- `triage_classifier.py` (per-thread LLM classification)
- `TriageInput`, `TriageDecision` protocol types
- `triage_mode.py` Anderson handler
- `LlmClient.invoke_skill` stub (replaced by `run_agentic_session`)
- All tests for the deleted modules

**Code preserved:**
- `FixerOutcome`, `ImplementTicketOutcome`, `ThreadEscalation`, `ReviewThread`, `Finding`, `ReviewFindings`, `SpecReviewInput`, `PlanReviewInput`, `DiffReviewInput`
- `decide_outcome` 4-way matrix, `render_convergence_summary`
- `AndersonFactory` Protocol (signature unchanged: takes union, returns union)
- Anderson's `spec_mode`, `plan_mode`, `diff_mode` semantics (same inputs, same `ReviewFindings` output) — but their *internals* upgrade from `llm.call()` to `llm.run_agentic_session()` so Anderson can read files, run git, use any skill during review
- `GitPusher` Protocol + `SubprocessGitPusher` (Phase 8b T4)
- `ThreadFetcher`, `ThreadResolver`, `SummaryCommentPoster` Protocols (Phase 8b T1-T3)
- All of Phase 8a test guardrails
- All Phase 4 outcome/convergence_summary code
- Watchdog daemon, pollers, state, CLI

---

## File structure

| File | Action | Responsibility |
|---|---|---|
| `src/smith_acp/shared/llm_client.py` | Modify | Replace `invoke_skill` with `run_agentic_session` |
| `src/smith_acp/shared/anthropic_llm_client.py` | Modify | Implement `run_agentic_session` via claude_agent_sdk |
| `src/smith_acp/shared/fake_llm_client.py` | Modify | Script-based fake for `run_agentic_session` |
| `src/smith_acp/protocol/pr_review_report.py` | Create | Smith's holistic report |
| `src/smith_acp/protocol/thread_outcome.py` | Create | One thread's classification + reasoning |
| `src/smith_acp/protocol/fixer_review_input.py` | Create | Input to Anderson's fixer-review mode |
| `src/smith_acp/protocol/fixer_review_output.py` | Create | Anderson's holistic validation |
| `src/smith_acp/protocol/thread_validation.py` | Create | One thread's validation by Anderson |
| `src/smith_acp/protocol/_base.py` | Modify | Update `AndersonInput`/`AndersonOutput` unions |
| `src/smith_acp/protocol/triage_input.py` | Delete | Per-thread anti-pattern |
| `src/smith_acp/protocol/triage_decision.py` | Delete | Per-thread anti-pattern |
| `src/smith_acp/protocol/__init__.py` | Modify | Re-export new types; remove old |
| `src/smith_acp/services/anderson/spec_mode.py` | Modify | Upgrade to `run_agentic_session` — Anderson reads + greps + skills |
| `src/smith_acp/services/anderson/plan_mode.py` | Modify | Upgrade to `run_agentic_session` |
| `src/smith_acp/services/anderson/diff_mode.py` | Modify | Upgrade to `run_agentic_session`; drop subprocess git-diff pre-fetch |
| `src/smith_acp/services/anderson/fixer_review_mode.py` | Create | Anderson's holistic fixer review handler |
| `src/smith_acp/services/anderson/triage_mode.py` | Delete | Replaced |
| `src/smith_acp/services/anderson/run.py` | Modify | Dispatcher: route `fixer-review`, drop `triage` |
| `src/smith_acp/services/anderson/prompts.py` | Modify | Add fixer-review prompt; drop triage prompt |
| `src/smith_acp/shared/anderson_factory.py` | Modify | Replace `register_decision` with `register_fixer_review` |
| `src/smith_acp/services/smith_fixer/quality_checker.py` | Create | Protocol + Fake + Subprocess for quality-check.sh |
| `src/smith_acp/services/smith_fixer/pr_review_handler.py` | Create | Builds prompts, calls `run_agentic_session` for Smith |
| `src/smith_acp/services/smith_fixer/run.py` | Modify | Holistic orchestrator (Smith → Anderson → optional Smith → push) |
| `src/smith_acp/services/smith_fixer/fix_applier.py` | Delete | Per-thread anti-pattern |
| `src/smith_acp/services/smith_fixer/triage_classifier.py` | Delete | Folded into Smith session |
| `src/smith_acp/services/smith_fixer/subprocess_fix_applier.py` | Delete | Replaced by holistic Smith session |

Plus all corresponding test additions/deletions.

---

## Design notes

### `run_agentic_session` semantics

The Claude Agent SDK's `query()` already supports an agentic flow: stream messages, tools, plugins, working directory. We wrap it to enforce a typed final JSON response.

Convention: the agent's LAST `AssistantMessage`'s text content MUST be valid JSON conforming to `output_type`. The system prompt makes this explicit ("At the end of your work, output a single JSON object matching the schema below — nothing else."). We extract the last assistant text, parse it with `output_type.model_validate_json`.

If the agent forgets to emit JSON at the end (e.g., signs off with prose), the parse fails and `pydantic.ValidationError` propagates to the caller. The orchestrator can choose to surface this as `FixerOutcome(result="error", ...)`.

Tool/plugin access: we pass `tools=None` and `plugins=None` to `ClaudeAgentOptions` — the SDK defaults to all installed. The system prompt steers what the agent SHOULD use; the SDK doesn't restrict what it CAN use.

### Smith's fixer-session system prompt

The `_SMITH_FIXER_SYSTEM_PROMPT` is explicit about holistic refactor and per-thread decisions:

```
You are Smith, addressing reviewer feedback on PR #{pr_number}.

You will receive a list of unresolved review threads. For each thread,
decide one of:
  - "fix": real, applicable, worth changing code for
  - "dismiss-not-applicable": the comment misreads code or refers to
    unrelated work
  - "dismiss-not-worth-it": technically valid but the fix would regress
    idiomatic design, code size, or reader cognition

CRITICAL guidance:
  - Default to "fix" when in doubt — Anderson validates dismissals
    separately; over-dismissing wastes everyone's time.
  - If multiple threads share a root cause, prefer one holistic
    refactor over multiple isolated edits.
  - You have full tool/skill access. Use Edit/Write to make changes,
    Read/Grep to understand the code, Bash if you need to run tests
    or git commands.

When you are done with all edits, output a single JSON object matching
the PrReviewReport schema. The JSON is the LAST thing you write — no
prose after it.
```

### Anderson's fixer-review system prompt

Adversarial — Anderson's job is to find what Smith got wrong.

```
You are Anderson, adversarially reviewing Smith's response to PR
#{pr_number} review feedback.

You will receive Smith's full report: per-thread decisions, reasoning,
and the files Smith edited. Your job is to evaluate each decision
holistically, with access to the worktree.

For each thread, decide:
  - "agree-fix" — Smith correctly fixed; the edit is sound
  - "agree-dismiss" — Smith's dismissal reasoning holds water
  - "disagree-must-fix" — Smith dismissed but should have fixed
  - "escalate" — needs human attention (irreconcilable disagreement
    or out-of-scope concern)

Additionally, surface any cross-thread observations Smith missed
(e.g., "the refactor in foo.py changes the public API but Smith
didn't update callers in bar.py").

You have full tool/skill access. Read files, run git diff, use
whatever skill helps you reason adversarially.

When done, output a single JSON object matching the
FixerReviewOutput schema. The JSON is the LAST thing you write.
```

### Holistic flow

```
┌─────────────────────────────────────────────────────────┐
│  smith_fixer_run                                        │
│                                                          │
│  1. fetch unresolved threads from PR (gh GraphQL)       │
│                                                          │
│  2. ONE Smith agentic session                           │
│     → reads threads, classifies + makes edits           │
│     → returns PrReviewReport (per-thread decisions      │
│       + files_edited + summary)                          │
│                                                          │
│  3. ONE Anderson agentic session                        │
│     → reviews report + worktree adversarially           │
│     → returns FixerReviewOutput (per-thread validation  │
│       + overall_concerns)                                │
│                                                          │
│  4. Process Anderson's verdict in code:                 │
│     - agree-fix          → counted as fix               │
│     - agree-dismiss      → counted as dismiss           │
│     - disagree-must-fix  → must edit; collect           │
│     - escalate           → add to escalations           │
│                                                          │
│  5. If any disagree-must-fix:                           │
│     ONE more Smith session for those edits only         │
│                                                          │
│  6. Single quality check (quality-check.sh)             │
│  7. Push once if any fixes; outcome via decide_outcome  │
└─────────────────────────────────────────────────────────┘
```

Notice: cap counts (fix_count, dismiss_count, escalations) come from Anderson's verdict, not Smith's report. Smith proposes; Anderson disposes. Drift-proof outcome accounting on top of holistic judgment.

---

### Task 1: LlmClient.run_agentic_session — extend Protocol + Fake + Anthropic

- [ ] **Files**:
  - Modify: `src/smith_acp/shared/llm_client.py`
  - Modify: `src/smith_acp/shared/fake_llm_client.py`
  - Modify: `src/smith_acp/shared/anthropic_llm_client.py`
  - Modify: `tests/shared/test_fake_llm_client.py`
  - Modify: `tests/shared/test_anthropic_llm_client.py`

- [ ] **Updated `llm_client.py`**:

```python
"""LlmClient Protocol — worker-facing LLM interface."""
from __future__ import annotations

from pathlib import Path
from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LlmClient(Protocol):
    """Worker-facing LLM interface.

    Two methods:
      - .call() — typed single-turn structured-output (no tools)
      - .run_agentic_session() — typed final-JSON with full tool/plugin
        access for the agent during the session
    """

    async def call(
        self,
        *,
        system: str,
        user: str,
        output_type: type[T],
    ) -> T: ...

    async def run_agentic_session(
        self,
        *,
        system: str,
        user: str,
        cwd: Path,
        output_type: type[T],
    ) -> T: ...
```

- [ ] **Updated `fake_llm_client.py`**:

Add a parallel script for agentic sessions. Each entry: `(prompt_fragment, response_model)`. On `.run_agentic_session(...)`, pop next, assert fragment in user, return canned response.

```python
"""FakeLlmClient — test double for LlmClient.call() and .run_agentic_session()."""
from __future__ import annotations

from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from smith_acp.shared.llm_call_record import LlmCallRecord

T = TypeVar("T", bound=BaseModel)


class FakeLlmClient:
    """Test double — scripted responses for both LlmClient methods.

    call_script: list of (prompt_fragment, response) for .call() invocations.
    agentic_session_script: list of (prompt_fragment, response) for
        .run_agentic_session() invocations.

    Each list is consumed in order; substring match against the user
    prompt; assertion fails on mismatch or script exhaustion.
    """

    def __init__(
        self,
        call_script: list[tuple[str, BaseModel]] | None = None,
        agentic_session_script: list[tuple[str, BaseModel]] | None = None,
    ) -> None:
        self._call_queue: list[tuple[str, BaseModel]] = list(call_script or [])
        self._session_queue: list[tuple[str, BaseModel]] = list(agentic_session_script or [])
        self.calls: list[LlmCallRecord] = []
        self.session_calls: list[LlmCallRecord] = []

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
            f"prompt mismatch: expected fragment {expected_fragment!r} not found "
            f"in user={user[:300]!r}"
        )
        assert isinstance(response, output_type), (
            f"output type mismatch: scripted response is {type(response).__name__}, "
            f"caller asked for {output_type.__name__}"
        )
        self.calls.append(LlmCallRecord(
            system=system, user=user, output_type_name=output_type.__name__,
        ))
        return response

    async def run_agentic_session(
        self,
        *,
        system: str,
        user: str,
        cwd: Path,
        output_type: type[T],
    ) -> T:
        del cwd
        assert self._session_queue, (
            f"unexpected agentic session (script exhausted): user={user[:200]!r}"
        )
        expected_fragment, response = self._session_queue.pop(0)
        assert expected_fragment in user, (
            f"session prompt mismatch: expected fragment {expected_fragment!r} not found "
            f"in user={user[:300]!r}"
        )
        assert isinstance(response, output_type), (
            f"session output type mismatch: scripted response is "
            f"{type(response).__name__}, caller asked for {output_type.__name__}"
        )
        self.session_calls.append(LlmCallRecord(
            system=system, user=user, output_type_name=output_type.__name__,
        ))
        return response
```

- [ ] **Updated `anthropic_llm_client.py`**:

Remove `.invoke_skill`. Add `.run_agentic_session` that uses `claude_agent_sdk.query` with `ClaudeAgentOptions(cwd=str(cwd))` — leaves `tools` and `plugins` unset (SDK defaults = all available). Same schema-via-prompt trick as `.call()`; extracts JSON from the LAST assistant message.

```python
"""AnthropicLlmClient — production LlmClient wrapping claude-agent-sdk."""
from __future__ import annotations

import json
from pathlib import Path
from typing import TypeVar

import claude_agent_sdk
from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, TextBlock
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class AnthropicLlmClient:
    """Production LlmClient backed by claude-agent-sdk."""

    def __init__(self, model: str = "claude-opus-4-7") -> None:
        self.model = model

    async def call(
        self, *, system: str, user: str, output_type: type[T],
    ) -> T:
        schema_json = json.dumps(output_type.model_json_schema())
        full_system = (
            f"{system}\n\n"
            "Respond with a single JSON object matching this schema exactly. "
            "Do not include any prose, markdown fencing, or explanation — "
            "only the raw JSON.\n\n"
            f"Schema:\n{schema_json}"
        )
        options = ClaudeAgentOptions(
            system_prompt=full_system,
            model=self.model,
            tools=[],  # pure text completion
        )
        text_parts: list[str] = []
        async for message in claude_agent_sdk.query(prompt=user, options=options):
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        text_parts.append(block.text)
        if not text_parts:
            raise RuntimeError("claude-agent-sdk produced no assistant text")
        raw_text = "".join(text_parts)
        return output_type.model_validate_json(raw_text)

    async def run_agentic_session(
        self, *, system: str, user: str, cwd: Path, output_type: type[T],
    ) -> T:
        """Agentic session with full tool/plugin access; typed final JSON."""
        schema_json = json.dumps(output_type.model_json_schema())
        full_system = (
            f"{system}\n\n"
            "When you have completed your work, output a single JSON object "
            "matching this schema as your final message. The JSON must be the "
            "LAST thing you write — no prose or commentary after it.\n\n"
            f"Schema:\n{schema_json}"
        )
        options = ClaudeAgentOptions(
            system_prompt=full_system,
            model=self.model,
            cwd=str(cwd),
            # tools and plugins unset → SDK defaults (all available)
        )

        last_assistant_text = ""
        async for message in claude_agent_sdk.query(prompt=user, options=options):
            if isinstance(message, AssistantMessage):
                text_blocks = [
                    b.text for b in message.content if isinstance(b, TextBlock)
                ]
                if text_blocks:
                    last_assistant_text = "".join(text_blocks)

        if not last_assistant_text:
            raise RuntimeError(
                "agentic session produced no final assistant text"
            )
        return output_type.model_validate_json(last_assistant_text)
```

- [ ] **Tests**:
  - Update `test_fake_llm_client.py` — add tests for `run_agentic_session` (script consumption, prompt mismatch assertion, output type mismatch assertion).
  - Update `test_anthropic_llm_client.py` — add a test that patches `claude_agent_sdk.query` (via `mocker.patch.object`) to yield AssistantMessage objects with TextBlock content, confirming the LAST assistant text is parsed as JSON.

- [ ] **Verify**: existing 407 tests still pass; new `run_agentic_session` tests pass.

- [ ] **Commit** with subject "Phase 4.5 P4.5-T1: LlmClient.run_agentic_session".

---

### Task 2: New holistic protocol types

- [ ] **Files**:
  - Create: `src/smith_acp/protocol/thread_outcome.py`
  - Create: `src/smith_acp/protocol/pr_review_report.py`
  - Create: `src/smith_acp/protocol/thread_validation.py`
  - Create: `src/smith_acp/protocol/fixer_review_input.py`
  - Create: `src/smith_acp/protocol/fixer_review_output.py`
  - Create: `tests/protocol/test_pr_review_report.py`
  - Create: `tests/protocol/test_fixer_review_input.py`
  - Create: `tests/protocol/test_fixer_review_output.py`

- [ ] **Source — `thread_outcome.py`**:

```python
"""ThreadOutcome — Smith's classification + reasoning for one review thread."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class ThreadOutcome(BaseModel):
    """Smith's per-thread classification + reasoning."""
    model_config = STRICT_CONFIG

    thread_id: str = Field(..., min_length=1)
    action: Literal["fix", "dismiss-not-applicable", "dismiss-not-worth-it"]
    reasoning: str = Field(..., min_length=1)
```

- [ ] **Source — `pr_review_report.py`**:

```python
"""PrReviewReport — Smith's holistic report after reviewing all PR threads."""
from __future__ import annotations

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.protocol.thread_outcome import ThreadOutcome


class PrReviewReport(BaseModel):
    """Smith's full report from one PR-review session."""
    model_config = STRICT_CONFIG

    thread_outcomes: list[ThreadOutcome] = Field(default_factory=lambda: [])
    files_edited: list[str] = Field(default_factory=lambda: [])
    summary: str = Field(default="")
```

- [ ] **Source — `thread_validation.py`**:

```python
"""ThreadValidation — Anderson's verdict on one of Smith's thread decisions."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG


class ThreadValidation(BaseModel):
    """Anderson's verdict on one ThreadOutcome from Smith."""
    model_config = STRICT_CONFIG

    thread_id: str = Field(..., min_length=1)
    decision: Literal[
        "agree-fix",          # Smith fixed; the edit is sound
        "agree-dismiss",      # Smith's dismissal reasoning holds
        "disagree-must-fix",  # Smith dismissed; Anderson says must fix
        "escalate",           # human attention required
    ]
    reason: str = Field(..., min_length=1)
```

- [ ] **Source — `fixer_review_input.py`**:

```python
"""FixerReviewInput — Anderson input for holistic fixer review."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.protocol.pr_review_report import PrReviewReport


class FixerReviewInput(BaseModel):
    """Anderson reviews Smith's full PrReviewReport against the worktree."""
    model_config = STRICT_CONFIG

    mode: Literal["fixer-review"]
    pr_number: int = Field(..., gt=0)
    smith_report: PrReviewReport
    target_repo: Path
    worktree: Path
```

- [ ] **Source — `fixer_review_output.py`**:

```python
"""FixerReviewOutput — Anderson's holistic verdict on Smith's PR-review session."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.protocol.thread_validation import ThreadValidation


class FixerReviewOutput(BaseModel):
    """Anderson's reply to a FixerReviewInput.

    thread_validations covers every thread in Smith's report.
    overall_concerns surfaces cross-thread observations Smith missed.
    """
    model_config = STRICT_CONFIG

    mode: Literal["fixer-review"]
    thread_validations: list[ThreadValidation] = Field(default_factory=lambda: [])
    overall_concerns: list[str] = Field(default_factory=lambda: [])
```

- [ ] **Update `src/smith_acp/protocol/__init__.py`**: re-export the five new types alongside existing exports.

- [ ] **Tests** — each new type gets a small test file (basic construction, validation errors, frozen+extra=forbid behaviour). Pattern matches existing protocol tests.

- [ ] **Verify + commit** with subject "Phase 4.5 P4.5-T2: holistic protocol types (PrReviewReport, FixerReview*, ThreadOutcome, ThreadValidation)".

---

### Task 3: Update AndersonInput/AndersonOutput unions + FakeAndersonFactory

- [ ] **Files**:
  - Modify: `src/smith_acp/protocol/_base.py` (the unions live here — check current location)
  - Modify: `src/smith_acp/shared/anderson_factory.py`
  - Modify: `tests/shared/test_anderson_factory.py`

First find where `AndersonInput`/`AndersonOutput` are defined. They're a type-alias union in the protocol package. Update:

```python
AndersonInput = (
    SpecReviewInput | PlanReviewInput | DiffReviewInput | FixerReviewInput
)
AndersonOutput = ReviewFindings | FixerReviewOutput
```

(Remove `TriageInput | TriageDecision` from the unions.)

- [ ] **Update `FakeAndersonFactory`**:

```python
class FakeAndersonFactory:
    """Test double supporting all 4 modes (spec/plan/diff review + fixer-review)."""

    def __init__(self) -> None:
        self._fixer_reviews: dict[int, FixerReviewOutput] = {}
        self._review_findings: dict[str, ReviewFindings] = {}
        self._review_findings_queue: dict[str, list[ReviewFindings]] = {}
        self.calls: list[_RecordedCall] = []

    def register_fixer_review(
        self, *, pr_number: int, output: FixerReviewOutput,
    ) -> None:
        self._fixer_reviews[pr_number] = output

    def register_review(self, *, mode: str, findings: ReviewFindings) -> None: ...
    def register_review_queue(
        self, *, mode: str, findings_list: list[ReviewFindings],
    ) -> None: ...

    async def invoke(self, input: AndersonInput) -> AndersonOutput:
        if isinstance(input, FixerReviewInput):
            self.calls.append(_RecordedCall(mode="fixer-review", key=str(input.pr_number)))
            if input.pr_number in self._fixer_reviews:
                return self._fixer_reviews[input.pr_number]
            # Default: agree with everything Smith proposed
            return FixerReviewOutput(
                mode="fixer-review",
                thread_validations=[
                    ThreadValidation(
                        thread_id=t.thread_id,
                        decision=(
                            "agree-fix" if t.action == "fix" else "agree-dismiss"
                        ),
                        reason=f"FakeAndersonFactory default: agree with Smith ({t.action})",
                    )
                    for t in input.smith_report.thread_outcomes
                ],
                overall_concerns=[],
            )
        # Existing spec/plan/diff dispatch
        mode = input.mode
        key = (
            str(input.artifact_path) if hasattr(input, "artifact_path")
            else str(getattr(input, "git_range", ""))
        )
        self.calls.append(_RecordedCall(mode=mode, key=key))
        queue = self._review_findings_queue.get(mode)
        if queue:
            return queue.pop(0)
        if mode in self._review_findings:
            return self._review_findings[mode]
        return ReviewFindings(mode="review", findings=[])
```

Note: `register_decision` is REMOVED entirely — no per-thread API.

- [ ] **Tests** — update `tests/shared/test_anderson_factory.py`: drop triage tests; add fixer-review tests (default agreement, register custom output, multiple calls).

- [ ] **Verify + commit** with subject "Phase 4.5 P4.5-T3: AndersonInput union + FakeAndersonFactory fixer-review".

---

### Task 4: Upgrade spec/plan/diff Anderson modes to agentic sessions

All three existing review modes get a uniform shape: each handler calls `llm.run_agentic_session` with a focused-but-permissive system prompt; the agent reads the artifact + worktree itself (via Read/Bash/Grep/Glob); diff_mode no longer pre-fetches git diff. Output type remains `ReviewFindings`.

- [ ] **Files**:
  - Modify: `src/smith_acp/services/anderson/spec_mode.py`
  - Modify: `src/smith_acp/services/anderson/plan_mode.py`
  - Modify: `src/smith_acp/services/anderson/diff_mode.py`
  - Modify: `src/smith_acp/services/anderson/prompts.py` (rewrite the three system prompts to mention full tool access; drop the artifact-content interpolation)
  - Modify: `tests/services/anderson/test_spec_mode.py`
  - Modify: `tests/services/anderson/test_plan_mode.py`
  - Modify: `tests/services/anderson/test_diff_mode.py`

- [ ] **Updated `spec_mode.py`** (representative — plan_mode and diff_mode follow the same shape):

```python
"""spec_review_run — Anderson reviews a spec markdown file as an agentic session."""
from __future__ import annotations

from smith_acp.protocol import ReviewFindings, SpecReviewInput
from smith_acp.services.anderson.prompts import (
    ANDERSON_SPEC_REVIEW_SYSTEM_PROMPT,
    build_spec_review_user_prompt,
)
from smith_acp.shared.llm_client import LlmClient


async def spec_review_run(
    input: SpecReviewInput, llm: LlmClient,
) -> ReviewFindings:
    """Run Anderson's spec-review session against target_repo."""
    return await llm.run_agentic_session(
        system=ANDERSON_SPEC_REVIEW_SYSTEM_PROMPT,
        user=build_spec_review_user_prompt(input),
        cwd=input.target_repo,
        output_type=ReviewFindings,
    )
```

- [ ] **Updated `prompts.py`** — three new system prompts (one per mode), all emphasising full tool/skill access:

```python
ANDERSON_SPEC_REVIEW_SYSTEM_PROMPT = """\
You are Anderson, adversarially reviewing a technical specification.

Your job: find what's wrong, vague, missing, or unsubstantiated.
Default to questioning. Be specific.

You have FULL tool and skill access:
  - Read the spec at the given path
  - Use Grep/Glob/Read to examine related code in the repository
  - Use Bash to run any local check that validates an assumption
  - Use any installed skill (elements-of-style for prose, debugging
    for reasoning about bugs, etc.) that helps adversarial review

Only report HIGH-CONFIDENCE issues (confidence 80-100). Empty findings
is a valid output — don't invent findings to look thorough.

Severity is one of {high, medium, low}; phase consumers focus on 'high'.

When done, output a single JSON object matching the ReviewFindings
schema. The JSON is the LAST thing you write — no prose after it.
"""


ANDERSON_PLAN_REVIEW_SYSTEM_PROMPT = """\
You are Anderson, adversarially reviewing an implementation plan.

Your job: find tasks that are too vague, missing dependencies,
placeholder code, conflicting signatures across tasks, missing
spec coverage. Default to questioning.

You have FULL tool and skill access:
  - Read the plan at the given path
  - Read the spec it's implementing (the plan should reference it)
  - Use Grep/Glob/Read to check whether referenced files/symbols exist
  - Use any skill that helps (writing-plans for our conventions,
    test-driven-development for verifying TDD discipline)

Only report HIGH-CONFIDENCE issues. Empty findings is valid.

When done, output a single JSON object matching the ReviewFindings
schema. The JSON is the LAST thing you write.
"""


ANDERSON_DIFF_REVIEW_SYSTEM_PROMPT = """\
You are Anderson, adversarially reviewing a diff produced by Smith.

Your job: find bugs, regressions, missing tests, scope creep, broken
patterns. Default to questioning.

You have FULL tool and skill access:
  - Run `git diff {git_range}` (and any other git command) via Bash
    to inspect what changed
  - Read the changed files + their callers + their tests
  - Use Grep/Glob to find related code
  - Run tests via Bash if useful
  - Use any installed skill that helps

Only report HIGH-CONFIDENCE issues. Empty findings is valid.

When done, output a single JSON object matching the ReviewFindings
schema. The JSON is the LAST thing you write.
"""


def build_spec_review_user_prompt(input: "SpecReviewInput") -> str:
    return (
        f"Review the spec at: {input.artifact_path}\n"
        f"This is review round {input.round} of at most 3.\n"
        f"Read the spec, examine the target repo for context, and report findings."
    )


def build_plan_review_user_prompt(input: "PlanReviewInput") -> str:
    return (
        f"Review the plan at: {input.artifact_path}\n"
        f"This is review round {input.round} of at most 3.\n"
        f"Read the plan (and its spec, which the plan should reference) "
        f"and report findings."
    )


def build_diff_review_user_prompt(input: "DiffReviewInput") -> str:
    return (
        f"Review the diff at git_range: {input.git_range}\n"
        f"Worktree: {input.worktree}\n"
        f"Round: {input.round} of at most 3.\n"
        f"Run `git diff {input.git_range}` and other git commands as "
        f"needed. Examine the changed files and report findings."
    )
```

Imports at the top of prompts.py: keep `from __future__ import annotations` and the typed-string-literal imports for SpecReviewInput etc.

- [ ] **Updated `plan_mode.py` and `diff_mode.py`** — same shape as spec_mode (call `run_agentic_session` with the corresponding system prompt and user-prompt builder). `diff_mode.py` no longer runs `subprocess.run(["git", "diff", ...])` — that responsibility moves into the agent.

- [ ] **Tests** — rewrite `test_spec_mode.py`, `test_plan_mode.py`, `test_diff_mode.py`:
  - Use `FakeLlmClient(agentic_session_script=[(fragment, ReviewFindings(...))])`
  - Drop any test that asserted on the pre-fetched git diff content (in diff_mode tests) — that work is now the agent's
  - Keep the empty-findings and high-severity-finding-shape tests; just route through `agentic_session_script` instead of `call_script`

- [ ] **Verify + commit** with subject "Phase 4.5 P4.5-T4: upgrade spec/plan/diff Anderson modes to agentic sessions".

---

### Task 5: Anderson fixer-review-mode handler

- [ ] **Files**:
  - Create: `src/smith_acp/services/anderson/fixer_review_mode.py`
  - Create: `tests/services/anderson/test_fixer_review_mode.py`
  - Modify: `src/smith_acp/services/anderson/prompts.py` (add fixer-review prompt)

- [ ] **Source — `fixer_review_mode.py`**:

```python
"""fixer_review_mode — Anderson's holistic review of Smith's PR-fix session.

Anderson runs as an agentic session: it has access to the worktree
(reads files, runs git diff) and can use any tool/skill that helps
adversarial review. Returns a typed FixerReviewOutput.
"""
from __future__ import annotations

from smith_acp.protocol import FixerReviewInput, FixerReviewOutput
from smith_acp.services.anderson.prompts import build_fixer_review_prompt
from smith_acp.shared.llm_client import LlmClient


async def fixer_review_run(
    input: FixerReviewInput, llm: LlmClient,
) -> FixerReviewOutput:
    """Run Anderson's holistic fixer-review session."""
    user_prompt = build_fixer_review_prompt(input)
    return await llm.run_agentic_session(
        system=_ANDERSON_FIXER_REVIEW_SYSTEM_PROMPT,
        user=user_prompt,
        cwd=input.worktree,
        output_type=FixerReviewOutput,
    )


_ANDERSON_FIXER_REVIEW_SYSTEM_PROMPT = """\
You are Anderson, adversarially reviewing Smith's response to PR review feedback.

You will receive Smith's full report: per-thread decisions (fix or
dismiss with reasoning), files Smith edited, and a summary.

Your job: evaluate each thread decision adversarially with access to
the worktree.

For each thread, decide one of:
  - "agree-fix": Smith correctly fixed; the edit is sound
  - "agree-dismiss": Smith's dismissal reasoning holds water
  - "disagree-must-fix": Smith dismissed but should have fixed
  - "escalate": needs human attention (irreconcilable disagreement
    or out-of-scope concern)

Default to questioning. Smith may have missed something. Be specific
about what's wrong in your reasoning.

Surface cross-thread observations: if the edits create new problems
not flagged in any single thread, flag them in `overall_concerns`.

You have full tool/skill access. Read files, run git diff, use any
skill that helps you reason adversarially.

When done, output a single JSON object matching the FixerReviewOutput
schema. The JSON is the LAST thing you write.
"""
```

- [ ] **Update `prompts.py`** — add `build_fixer_review_prompt(input)` that serializes Smith's report into a readable user prompt.

```python
def build_fixer_review_prompt(input: FixerReviewInput) -> str:
    """Format Smith's report as a user prompt for Anderson."""
    report = input.smith_report
    lines = [
        f"PR #{input.pr_number} — Smith's report on the review feedback.",
        "",
        f"Summary: {report.summary}",
        "",
        f"Files edited: {', '.join(report.files_edited) or '(none)'}",
        "",
        "Per-thread decisions:",
    ]
    for t in report.thread_outcomes:
        lines.append(f"  - {t.thread_id}: {t.action}")
        lines.append(f"      reasoning: {t.reasoning}")
    lines.append("")
    lines.append(
        "Validate each decision. Read the worktree and the diff "
        "(git diff origin/main) to see what Smith actually changed."
    )
    return "\n".join(lines)
```

- [ ] **Test — `test_fixer_review_mode.py`**: use `FakeLlmClient` with a scripted `agentic_session_script` entry; assert the handler returns the canned output.

- [ ] **Verify + commit** with subject "Phase 4.5 P4.5-T5: anderson fixer_review_mode".

---

### Task 6: Update anderson_run dispatcher + delete triage_mode

- [ ] **Files**:
  - Modify: `src/smith_acp/services/anderson/run.py` (add fixer-review routing; drop triage)
  - Delete: `src/smith_acp/services/anderson/triage_mode.py`
  - Delete: `tests/services/anderson/test_triage_mode.py`
  - Modify: `tests/services/anderson/test_run.py` (drop triage test, add fixer-review test)

- [ ] **Updated dispatch** in `run.py`:

```python
async def anderson_run(input: AndersonInput, llm: LlmClient) -> AndersonOutput:
    """Top-level dispatcher for Anderson worker."""
    if isinstance(input, SpecReviewInput):
        return await spec_review_run(input, llm)
    if isinstance(input, PlanReviewInput):
        return await plan_review_run(input, llm)
    if isinstance(input, DiffReviewInput):
        return await diff_review_run(input, llm)
    if isinstance(input, FixerReviewInput):
        return await fixer_review_run(input, llm)
    raise AssertionError(f"unhandled AndersonInput variant: {type(input).__name__}")
```

The match-style is fine if preferred. pyright's exhaustiveness check protects against drift.

- [ ] **Verify + commit** with subject "Phase 4.5 P4.5-T6: anderson dispatcher routes fixer-review; drop triage_mode".

---

### Task 7: QualityChecker Protocol + Fake + Subprocess

- [ ] **Files**:
  - Create: `src/smith_acp/services/smith_fixer/quality_checker.py`
  - Create: `tests/services/smith_fixer/test_quality_checker.py`

- [ ] **Source**:

```python
"""QualityChecker — runs the target repo's quality-check.sh.

Production: shells out to `./quality-check.sh` in the worktree.
Tests use FakeQualityChecker.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict


class QualityCheckOutcome(BaseModel):
    """Result of one quality-check.sh invocation."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    passed: bool
    error_message: str | None = None


class QualityChecker(Protocol):
    """Run the target repo's quality-check.sh."""

    async def run(self, *, worktree: Path) -> QualityCheckOutcome: ...


class FakeQualityChecker:
    """Test double. Defaults to pass; can be configured to fail next."""

    def __init__(self) -> None:
        self._next_failure: str | None = None
        self.calls: list[Path] = []

    def fail_next(self, error_message: str) -> None:
        self._next_failure = error_message

    async def run(self, *, worktree: Path) -> QualityCheckOutcome:
        self.calls.append(worktree)
        if self._next_failure is not None:
            msg = self._next_failure
            self._next_failure = None
            return QualityCheckOutcome(passed=False, error_message=msg)
        return QualityCheckOutcome(passed=True)


class SubprocessQualityChecker:
    """Production QualityChecker — runs ./quality-check.sh in the worktree."""

    def __init__(self, *, script_path: str = "./quality-check.sh") -> None:
        self._script_path = script_path

    async def run(self, *, worktree: Path) -> QualityCheckOutcome:
        proc = await asyncio.create_subprocess_exec(
            self._script_path,
            cwd=str(worktree),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_bytes, stderr_bytes = await proc.communicate()
        if proc.returncode == 0:
            return QualityCheckOutcome(passed=True)
        stderr = stderr_bytes.decode("utf-8", errors="replace")
        stdout = stdout_bytes.decode("utf-8", errors="replace")
        return QualityCheckOutcome(
            passed=False,
            error_message=(
                f"quality-check.sh failed (exit {proc.returncode}): "
                f"{(stderr or stdout).strip()[:500]}"
            ),
        )
```

- [ ] **Test**: standard Protocol-conformance + Fake behavior + Subprocess pass/fail via `fp` fixture.

- [ ] **Verify + commit** with subject "Phase 4.5 P4.5-T7: QualityChecker Protocol + Fake + Subprocess".

---

### Task 8: Rewrite smith_fixer_run + tests

- [ ] **Files**:
  - Modify: `src/smith_acp/services/smith_fixer/run.py`
  - Create: `src/smith_acp/services/smith_fixer/pr_review_handler.py`
  - Rewrite: `tests/services/smith_fixer/test_run.py`

- [ ] **`pr_review_handler.py`** — encapsulates the Smith agentic session:

```python
"""pr_review_handler — runs Smith's holistic PR-review agentic session."""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from smith_acp.protocol import PrReviewReport
from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.shared.llm_client import LlmClient


_SMITH_FIXER_SYSTEM_PROMPT = """\
You are Smith, addressing reviewer feedback on a pull request.

You will receive a list of unresolved review threads. For each thread,
decide one of:
  - "fix": real, applicable, worth changing code for
  - "dismiss-not-applicable": the comment misreads code or refers to
    unrelated work
  - "dismiss-not-worth-it": technically valid but the fix would regress
    idiomatic design, code size, or reader cognition

CRITICAL guidance:
  - Default to "fix" when in doubt. Anderson validates dismissals
    separately; over-dismissing wastes everyone's time.
  - If multiple threads share a root cause, prefer ONE holistic
    refactor over multiple isolated edits. Capture this in the
    `summary` field and reference the shared cause in each thread's
    reasoning.
  - Make all the edits in this session using Edit/Write. Use
    Read/Grep to understand the code first.
  - You have full tool and skill access — use whatever helps.

When you are done with all edits, output a single JSON object matching
the PrReviewReport schema. The JSON is the LAST thing you write —
no prose or commentary after it.
"""


async def run_smith_pr_review(
    *,
    threads: Sequence[ReviewThread],
    worktree: Path,
    llm: LlmClient,
) -> PrReviewReport:
    """Smith's primary fixer session — classify + edit holistically."""
    user_prompt = _format_threads(threads)
    return await llm.run_agentic_session(
        system=_SMITH_FIXER_SYSTEM_PROMPT,
        user=user_prompt,
        cwd=worktree,
        output_type=PrReviewReport,
    )


async def run_smith_overrule_fix(
    *,
    threads_to_fix: Sequence[ReviewThread],
    worktree: Path,
    llm: LlmClient,
) -> PrReviewReport:
    """Second Smith session — Anderson overruled these dismissals; fix them."""
    user_prompt = (
        "Anderson overruled the following dismissals. You must now fix each. "
        "Make the edits using Edit/Write. When done, output a JSON PrReviewReport "
        "describing what you changed.\n\n"
        + _format_threads(threads_to_fix)
    )
    return await llm.run_agentic_session(
        system=_SMITH_FIXER_SYSTEM_PROMPT,
        user=user_prompt,
        cwd=worktree,
        output_type=PrReviewReport,
    )


def _format_threads(threads: Sequence[ReviewThread]) -> str:
    if not threads:
        return "No unresolved review threads."
    lines = ["Unresolved review threads:\n"]
    for t in threads:
        line_suffix = f":{t.line}" if t.line is not None else ""
        lines.append(
            f"- thread_id={t.thread_id}\n"
            f"  file={t.path}{line_suffix}\n"
            f"  author={t.author}\n"
            f"  body: {t.body}\n"
        )
    lines.append(
        "\nClassify each thread, make any edits, then output the JSON report."
    )
    return "\n".join(lines)
```

- [ ] **Rewritten `run.py`**:

```python
"""smith_fixer_run — top-level orchestrator for one fix round (holistic).

Workflow:
  1. ONE Smith agentic session — classify + edit all threads holistically.
  2. ONE Anderson agentic session — review Smith's report against the worktree.
  3. If Anderson disagreed with any dismissals (disagree-must-fix), ONE more
     Smith session for those edits.
  4. Single quality check.
  5. Single git push if any fixes.
  6. decide_outcome(fix_count, dismiss_count, push_succeeded) → FixerOutcome.

Cap counts and outcome accounting derive from Anderson's verdict, not
Smith's report — drift-proof outcome on top of holistic judgment.
"""
from __future__ import annotations

from collections.abc import Sequence

from smith_acp.protocol import (
    FixerOutcome,
    FixerReviewInput,
    FixPrRoundInput,
    ThreadEscalation,
)
from smith_acp.services.smith_fixer.outcome import decide_outcome
from smith_acp.services.smith_fixer.pr_review_handler import (
    run_smith_overrule_fix,
    run_smith_pr_review,
)
from smith_acp.services.smith_fixer.quality_checker import QualityChecker
from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.services.smith_fixer.git_pusher import GitPusher
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient


async def smith_fixer_run(
    *,
    input: FixPrRoundInput,
    llm: LlmClient,
    threads: Sequence[ReviewThread],
    anderson_factory: AndersonFactory,
    quality_checker: QualityChecker,
    pusher: GitPusher,
) -> FixerOutcome:
    """Run one fix round, holistic."""
    if not threads:
        return FixerOutcome(result="degenerate", fix_count=0, dismiss_count=0)

    # 1. Smith session — classify + edit holistically
    report = await run_smith_pr_review(
        threads=threads, worktree=input.worktree, llm=llm,
    )

    # 2. Anderson session — adversarial review
    anderson_output = await anderson_factory.invoke(FixerReviewInput(
        mode="fixer-review",
        pr_number=input.pr_number,
        smith_report=report,
        target_repo=input.target_repo,
        worktree=input.worktree,
    ))
    # Pyright narrowing: FixerReviewInput always returns FixerReviewOutput
    from smith_acp.protocol import FixerReviewOutput
    assert isinstance(anderson_output, FixerReviewOutput)

    # 3. Process Anderson's verdict in code
    fix_count = 0
    dismiss_count = 0
    escalations: list[ThreadEscalation] = []
    threads_by_id = {t.thread_id: t for t in threads}
    overruled_threads: list[ReviewThread] = []

    for v in anderson_output.thread_validations:
        match v.decision:
            case "agree-fix":
                fix_count += 1
            case "agree-dismiss":
                dismiss_count += 1
            case "disagree-must-fix":
                if v.thread_id in threads_by_id:
                    overruled_threads.append(threads_by_id[v.thread_id])
            case "escalate":
                dismiss_count += 1
                escalations.append(ThreadEscalation(
                    thread_id=v.thread_id, reason=v.reason,
                ))

    # 4. If Anderson overruled, run a second Smith session for those edits
    if overruled_threads:
        await run_smith_overrule_fix(
            threads_to_fix=overruled_threads, worktree=input.worktree, llm=llm,
        )
        fix_count += len(overruled_threads)

    # 5. Quality check (skip if no fixes happened — nothing to check)
    if fix_count > 0:
        quality = await quality_checker.run(worktree=input.worktree)
        if not quality.passed:
            return FixerOutcome(
                result="stuck",
                reason=quality.error_message or "quality check failed",
                fix_count=fix_count,
                dismiss_count=dismiss_count,
                escalations=escalations,
            )

    # 6. Push once if any fixes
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

- [ ] **Rewritten `test_run.py`** — covers:
  - No threads → degenerate
  - One thread, agent fixes, Anderson agrees → continuing
  - One thread, agent dismisses, Anderson agrees → converged
  - One thread, agent dismisses, Anderson disagrees → overrule session runs → continuing
  - Anderson escalates → escalations recorded
  - Quality check fails → stuck
  - Push fails → stuck

Tests use `FakeLlmClient(agentic_session_script=...)` to script the two Smith sessions + `FakeAndersonFactory.register_fixer_review` for the Anderson side.

- [ ] **Verify + commit** with subject "Phase 4.5 P4.5-T8: smith_fixer_run holistic orchestrator".

---

### Task 9: Delete dead code

After T7 lands and all tests pass, sweep the obsolete modules:

- [ ] **Delete**:
  - `src/smith_acp/protocol/triage_input.py`
  - `src/smith_acp/protocol/triage_decision.py`
  - `src/smith_acp/services/smith_fixer/fix_applier.py`
  - `src/smith_acp/services/smith_fixer/triage_classifier.py`
  - `src/smith_acp/services/smith_fixer/subprocess_fix_applier.py`
  - `tests/services/smith_fixer/test_fix_applier.py`
  - `tests/services/smith_fixer/test_triage_classifier.py`
  - `tests/services/smith_fixer/test_subprocess_fix_applier.py`

- [ ] **Update**:
  - `src/smith_acp/protocol/__init__.py` — drop `TriageInput`/`TriageDecision` re-exports
  - Any straggler import in `smith_fixer/__init__.py` or `services/__init__.py`

- [ ] **Verify**: `grep -rn "TriageInput\|TriageDecision\|FixApplier\|FakeFixApplier\|SubprocessFixApplier\|triage_classifier\|classify_thread" src/ tests/` returns zero matches.

- [ ] **Run full suite, pyright, ruff** — all clean.

- [ ] **Commit** with subject "Phase 4.5 P4.5-T9: delete per-thread architecture (TriageInput/TriageDecision, fix_applier, triage_classifier, subprocess_fix_applier)".

---

### Task 10: Phase-level review

After T1-T9 land:

- [ ] `uv run pytest -q` — all green.
- [ ] `uv run pyright src/ tests/` — clean.
- [ ] `uv run ruff check src/ tests/` — clean.
- [ ] Dispatch phase-level review subagent.

---

## Self-review

**Spec coverage.** Phase 4.5 delivers the holistic redesign:
- Smith does one agentic session per round (max judgment).
- Anderson does one agentic session per invocation, across ALL FOUR modes: spec, plan, diff, fixer-review. Anderson can read files, run git, use any skill — every time it's invoked.
- Per-thread Smith dispatch and per-dismissal Anderson loop are gone.
- Outcome accounting, cap arithmetic, push decision, escalation routing stay in code.
- `decide_outcome`, `FixerOutcome`, `ThreadEscalation`, `ReviewFindings` — all unchanged.

**Agent freedom.** `run_agentic_session` defaults to all-tools-all-plugins. System prompts STRONGLY RECOMMEND but never restrict. Smith can use any skill to think; Anderson can use any skill to critique. Anderson's spec/plan/diff/fixer-review modes all share the same maximum-freedom shape.

**Test isolation.** All tests use `FakeLlmClient` (scripted agentic_session_script) for the LLM and `FakeAndersonFactory.register_fixer_review` for Anderson. No real claude-agent-sdk calls in tests. The Phase 8a guards are still the backstop.

**Type discipline.** Every cross-process / cross-component message is a pydantic model with `STRICT_CONFIG`. The orchestrator pattern-matches on `ThreadValidation.decision` exhaustively — pyright catches any new variant that isn't handled.

**Phase 8c readiness afterward.** After 4.5, smith-impl's redesign (Phase 5.5) follows the same pattern: each gate is one `run_agentic_session` call with a focused-but-permissive system prompt. The protocol additions here (`run_agentic_session` on LlmClient) are reusable; smith-impl just needs to use it.
