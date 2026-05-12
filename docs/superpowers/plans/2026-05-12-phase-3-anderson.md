# Phase 3 — Anderson Worker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Implement the real `anderson` worker that processes one ACP run = one review or one triage decision. Single service, four modes (spec/plan/diff/triage), each dispatched by Python pattern-matching on the typed input. Real `AnthropicLlmClient.call()` wiring goes in alongside (with claude-agent-sdk mocked at the SDK level in tests).

**Architecture:** Single `anderson_run(input: AndersonInput, llm: LlmClient) -> AndersonOutput` entry point. Mode-specific prompt builders compose system prompts from a base template + CLAUDE.md hierarchy (for diff/triage modes) + the mode's lens. Structured output via pydantic models the SDK is instructed to return. The `confidence >= 80` filter is a Python post-step on the LLM's raw findings — not a rule the LLM might forget.

**Tech Stack:** Phase 0+1+2 carries forward. Phase 3 adds active use of `claude-agent-sdk` (with `respx` or similar for mocking the underlying HTTP layer, OR mocking the SDK's query function directly — whichever the survey shows is cleanest).

---

## File structure landing in this phase

| File | Responsibility |
|---|---|
| `docs/notes/claude-agent-sdk-api.md` | Reference: how to call claude-agent-sdk + how to mock it for tests |
| `src/smith_acp/services/anderson/__init__.py` | Package marker |
| `src/smith_acp/services/anderson/prompts.py` | Mode-specific system-prompt builders (5 functions, no classes) |
| `src/smith_acp/services/anderson/run.py` | `anderson_run(input, llm)` — top-level entry, dispatches by mode |
| `src/smith_acp/services/anderson/spec_mode.py` | `review_spec(input, llm) -> ReviewFindings` |
| `src/smith_acp/services/anderson/plan_mode.py` | `review_plan(input, llm) -> ReviewFindings` |
| `src/smith_acp/services/anderson/diff_mode.py` | `review_diff(input, llm) -> ReviewFindings` |
| `src/smith_acp/services/anderson/triage_mode.py` | `triage_dismissal(input, llm) -> TriageDecision` |
| `src/smith_acp/shared/anthropic_llm_client.py` | (modify) wire `.call()` to claude-agent-sdk |

Plus matching test files under `tests/services/anderson/` and `tests/shared/`.

---

### Task 1: Survey claude-agent-sdk

Mirrors Phase 2 Task 1 — quick reference doc for subsequent tasks.

- [ ] **Inspect installed package**:

```bash
cd /Users/lukas.rieger/StudioProjects/smith-agent-acp
uv run python -c "import claude_agent_sdk; print(sorted(name for name in dir(claude_agent_sdk) if not name.startswith('_')))"
find .venv -name "*.py" -path "*claude_agent_sdk*" | head -20
```

- [ ] **Read key source files** with the Read tool to find:
  - The function/class that issues a single Claude API call
  - How to pass system prompt + user prompt
  - How to request structured output (pydantic-typed) — does it support `tools=[]` + tool-call extraction, or `response_format` style?
  - Whether the SDK accepts an injected HTTP transport for testing (httpx-style)
  - How to load plugins (Phase 5 will need this)

- [ ] **Write `docs/notes/claude-agent-sdk-api.md`** with:
  - Top-level exports & version
  - Single-call signature (what we'll use in `AnthropicLlmClient.call()`)
  - Structured-output mechanism
  - Mocking strategy: do we monkeypatch `claude_agent_sdk.query` or mock an underlying http client? Document which.
  - Plugin loading (notes for Phase 5; can be brief)
  - Any quirks (like the acp-sdk `self_registration=False` finding)

- [ ] **Commit**:

```bash
mkdir -p docs/notes
git add docs/notes/claude-agent-sdk-api.md
git commit -m "Phase 3: survey claude-agent-sdk API surface

Reference doc for AnthropicLlmClient.call() wiring and test mocking
strategy. Subsequent tasks consume this instead of re-discovering.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: AnthropicLlmClient.call() wiring + tests

Wire the production LLM call. Tests mock at the level the survey identifies (likely a monkeypatch of `claude_agent_sdk.query` or similar entry point — no real Anthropic API).

- [ ] **Files**:
  - Modify: `src/smith_acp/shared/anthropic_llm_client.py`
  - Modify: `tests/shared/test_anthropic_llm_client.py`

- [ ] **Test** — extend the existing file. Add a test that monkeypatches the SDK's query function (exact symbol depends on Task 1's findings) to return a canned response, and verifies that `AnthropicLlmClient.call()`:
  1. Passes through `system` and `user` correctly
  2. Validates the response against the requested `output_type` pydantic model
  3. Returns a typed instance, not a dict
  4. Raises a useful error if the SDK returns malformed JSON

Example shape (adjust to actual SDK API):
```python
@pytest.mark.asyncio
async def test_call_returns_typed_output(monkeypatch) -> None:
    from smith_acp.shared.anthropic_llm_client import AnthropicLlmClient
    import claude_agent_sdk
    
    async def fake_query(prompt, options=None):   # adjust signature
        yield {"role": "assistant", "content": '{"summary": "ok", "confidence": 90}'}
    
    monkeypatch.setattr(claude_agent_sdk, "query", fake_query)
    
    client = AnthropicLlmClient()
    result = await client.call(system="x", user="y", output_type=_SomeOutput)
    assert result.summary == "ok"
    assert result.confidence == 90
```

- [ ] **Source**: implement `AnthropicLlmClient.call()` using the SDK pattern from the survey. Strip the `NotImplementedError`. Keep `invoke_skill()` raising — Phase 5's territory.

- [ ] **Verify** all 3 of: full pytest suite, pyright strict, ruff. Commit.

---

### Task 3: Mode-specific prompt builders

Five functions in `services/anderson/prompts.py`:
- `base_anderson_prompt()` — opens with "You are Mr. Anderson, Smith's adversarial reviewer..."
- `spec_review_prompt(input, claude_md)` — base + spec-mode lens
- `plan_review_prompt(input, claude_md)` — base + plan-mode lens
- `diff_review_prompt(input, claude_md)` — base + diff-mode lens
- `triage_prompt(input, claude_md)` — base + triage-mode lens

Each returns a tuple `(system: str, user: str)` ready for `LlmClient.call()`.

- [ ] **Files**:
  - Create: `src/smith_acp/services/anderson/__init__.py`
  - Create: `src/smith_acp/services/anderson/prompts.py`
  - Create: `tests/services/anderson/__init__.py`
  - Create: `tests/services/anderson/test_prompts.py`

- [ ] **Test**: assert each prompt builder
  - Includes the mode name in the system prompt
  - Includes the artifact-specific context (path, range, thread_id, etc.) in the user prompt
  - Includes the CLAUDE.md hierarchy for diff/triage modes (and excludes it for spec/plan)
  - Mentions the confidence ≥ 80 filter in the system prompt

- [ ] **Source**: each prompt builder is a function returning `(system, user)`. The base prompt is a constant string; mode-specific lenses append. CLAUDE.md content is injected when present.

- [ ] **Verify + commit**.

---

### Task 4: spec-mode handler

- [ ] **Files**:
  - Create: `src/smith_acp/services/anderson/spec_mode.py` with `async def review_spec(input: SpecReviewInput, llm: LlmClient) -> ReviewFindings`
  - Create: `tests/services/anderson/test_spec_mode.py`

- [ ] **Test** with `FakeLlmClient` returning a canned `ReviewFindings` (3 findings, 1 at confidence 75 to verify filter):
  - Reads the artifact file
  - Calls `llm.call(...)` with the spec prompt and `output_type=_RawSpecFindings`
  - Filters findings to confidence ≥ 80
  - Returns `ReviewFindings(mode="review", findings=[...])`

- [ ] **Source**:

```python
"""review_spec — Anderson's spec-mode review handler."""
from __future__ import annotations

from pydantic import BaseModel

from smith_acp.protocol import Finding, ReviewFindings, SpecReviewInput
from smith_acp.services.anderson.prompts import spec_review_prompt
from smith_acp.shared.claude_md import load_claude_md_hierarchy
from smith_acp.shared.llm_client import LlmClient


class _RawFinding(BaseModel):
    """Untyped severity/confidence from the LLM — we filter below."""
    severity: str
    confidence: int
    location: str
    issue: str
    suggestion: str


class _RawReview(BaseModel):
    findings: list[_RawFinding]


async def review_spec(input: SpecReviewInput, llm: LlmClient) -> ReviewFindings:
    """Anderson reviews a spec document. Filters to confidence ≥ 80, severity high."""
    # Spec mode doesn't need CLAUDE.md — it's repo-architectural, not code review.
    artifact_content = input.artifact_path.read_text()
    system, user = spec_review_prompt(input, artifact_content=artifact_content)
    raw = await llm.call(system=system, user=user, output_type=_RawReview)
    
    filtered: list[Finding] = []
    for f in raw.findings:
        if f.severity not in ("high", "medium", "low"):
            continue
        if not 80 <= f.confidence <= 100:
            continue
        filtered.append(Finding(
            severity=f.severity,
            confidence=f.confidence,
            location=f.location,
            issue=f.issue,
            suggestion=f.suggestion,
        ))
    
    return ReviewFindings(mode="review", findings=filtered)
```

- [ ] **Verify + commit**.

---

### Task 5: plan-mode handler

Mirror of Task 4 for `PlanReviewInput`. Same shape; different prompt builder; reads plan file (also no CLAUDE.md needed at this stage — plan is a doc, not code).

- [ ] Files, test, source, commit per the pattern.

---

### Task 6: diff-mode handler

`DiffReviewInput`. Loads CLAUDE.md hierarchy (worktree → target). Calls `git diff <range>` (via `subprocess.run`) to get the diff text. Passes diff + CLAUDE.md to the LLM.

- [ ] **Files**:
  - Create: `src/smith_acp/services/anderson/diff_mode.py`
  - Create: `tests/services/anderson/test_diff_mode.py`

- [ ] **Test**: in a `tmp_path` git repo with a synthetic commit, verify `review_diff` runs `git diff` correctly and the resulting findings are filtered. Mock `subprocess.run` if needed to avoid relying on system git in CI (probably not needed — git is universally available).

- [ ] **Source**: similar to spec_mode but with `git diff` invocation and CLAUDE.md injection.

- [ ] **Verify + commit**.

---

### Task 7: triage-mode handler

`TriageInput` — validates a smith-fixer dismissal proposal. Returns `TriageDecision(decision="drop"|"hold"|"escalate")`.

- [ ] **Files**:
  - Create: `src/smith_acp/services/anderson/triage_mode.py`
  - Create: `tests/services/anderson/test_triage_mode.py`

- [ ] **Test**: FakeLlmClient returns `TriageDecision`-shaped output; verify handler reads code at thread's location, includes CLAUDE.md, calls LLM, returns typed decision. **Default-to-hold** logic: if the LLM returns ambiguous output, the handler maps to hold (per anderson spec).

- [ ] **Source**: similar pattern. The LLM is asked to return `decision` + `reason`; the handler maps to `TriageDecision`.

- [ ] **Verify + commit**.

---

### Task 8: anderson_run — top-level entry

`async def anderson_run(input: AndersonInput, llm: LlmClient) -> AndersonOutput` — dispatches by mode via pattern match.

- [ ] **Files**:
  - Create: `src/smith_acp/services/anderson/run.py`
  - Create: `tests/services/anderson/test_run.py`

- [ ] **Test**: with FakeLlmClient, run each of the four modes through `anderson_run` and verify the right handler fires.

- [ ] **Source**:

```python
"""anderson_run — top-level Anderson worker entry point."""
from __future__ import annotations

from smith_acp.protocol import (
    AndersonInput,
    AndersonOutput,
    DiffReviewInput,
    PlanReviewInput,
    SpecReviewInput,
    TriageInput,
)
from smith_acp.services.anderson.diff_mode import review_diff
from smith_acp.services.anderson.plan_mode import review_plan
from smith_acp.services.anderson.spec_mode import review_spec
from smith_acp.services.anderson.triage_mode import triage_dismissal
from smith_acp.shared.llm_client import LlmClient


async def anderson_run(input: AndersonInput, llm: LlmClient) -> AndersonOutput:
    """Dispatch by mode. The discriminated union makes this exhaustive."""
    match input:
        case SpecReviewInput():
            return await review_spec(input, llm)
        case PlanReviewInput():
            return await review_plan(input, llm)
        case DiffReviewInput():
            return await review_diff(input, llm)
        case TriageInput():
            return await triage_dismissal(input, llm)
```

- [ ] **Verify + commit**.

---

### Task 9: Wire anderson into the services/__init__.py + dispatcher integration test

- [ ] Re-export `anderson_run` from `services/__init__.py` so the daemon can `from smith_acp.services import anderson_run`.
- [ ] Add an integration test in `tests/watchdog/test_dispatcher.py` that uses a real Anderson (via FakeLlmClient) inside a daemon dispatch flow.
- [ ] Commit.

---

## Self-review notes

**Spec coverage**: Phase 3 from the spec is "Anderson worker (~2 days). Single ACP call in, single typed output — no internal orchestration loop." Tasks 2-8 cover this fully. Task 1 is groundwork; Task 9 is integration sanity.

**No external services**: Anderson's `LlmClient` is injected. Tests use FakeLlmClient. `AnthropicLlmClient.call()` wires to claude-agent-sdk but its test monkey-patches the SDK so no real Anthropic API call happens.

**Deferrals**:
- SubprocessWorkerSpawner that actually spawns anderson as a subprocess: still deferred to Phase 2.x (or a combined post-Phase-5 task)
- ACP-over-UDS transport: still deferred
- Anderson's `--follow` streaming during long reviews: deferred (single-shot calls only)
