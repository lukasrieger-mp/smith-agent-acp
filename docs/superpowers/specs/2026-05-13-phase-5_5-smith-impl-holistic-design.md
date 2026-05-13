# Phase 5.5 — smith-impl Holistic Redesign (design spec)

**Status:** approved 2026-05-13
**Predecessor:** Phase 4.5 (smith-fixer + Anderson holistic redesign)
**Successor (likely):** Phase 8c (smith-impl production wiring)

## Goal

Apply the Phase 4.5 holistic-session pattern to smith-impl. Each gate (`gate_spec`, `gate_plan`, `gate_impl`) and `enrich_brief` runs as one `LlmClient.run_agentic_session` call with a focused-but-permissive system prompt. Remove the `SkillRunner` per-step abstraction and the `ReviseArtifactFn` per-round revision callback. Round-cap, gate sequencing, convergence detection, and outcome accounting stay in code.

## Architectural principle (reaffirmed)

| What | Where | Why |
|---|---|---|
| Contracts (round cap = 3, convergence = "no high-severity findings", gate sequencing, outcome enum, error routing) | Code | Drift-proof |
| Judgment (which skill to invoke, when to iterate on quality-check, how to revise in response to Anderson's findings) | Agent | This is what the agent is for; constraining it makes it dumber, not safer |

The previous design constrained both. This phase removes the constraint on judgment.

Tool/plugin access for every gate session: `tools=None`, `plugins=None` to `ClaudeAgentOptions` — the SDK defaults to all installed. System prompts STRONGLY RECOMMEND skills but never restrict access.

## What's in Phase 5.5

**Architectural changes:**
1. Three new gate-session modules — `spec_session.py`, `plan_session.py`, `impl_session.py` — each exposes `run_<gate>_session(...)` that wraps one `run_agentic_session` call.
2. `enrich_brief` switches from `llm.call` (single-turn structured output) to `llm.run_agentic_session` so the agent can grep the repo, read past tickets, and reference CLAUDE.md while drafting the brief. Output type stays `_BriefDraft(body: str)` — minimal for now, can expand later.
3. The three gate orchestrators (`gate_spec`, `gate_plan`, `gate_impl`) become thin wrappers around a reshaped `gate_with_anderson_loop`. The loop takes a `session_fn` callback (called once per round with `prior_findings`, `round_num`, and `prior_artifact`) and a `build_review_input` callback (called once per round to construct the right `AndersonInput` variant). No separate reviser; the gate session does its own revision.
4. `smith_impl_run` signature shrinks: drop `skill_runner` and `reviser` parameters.
5. `gate_impl` retains the `WorktreeBaseliner` step but computes `git_range` ONCE before the loop (the baseline doesn't shift between revision rounds within the same worktree).

**Code removed:**
- `src/smith_acp/shared/skill_runner.py` — `SkillRunner` Protocol + `FakeSkillRunner`.
- `src/smith_acp/services/smith_impl/revise_artifact.py` — `ReviseArtifactFn` Protocol + `FakeReviseArtifact`.
- Their test files.
- Every `SkillRunner` / `FakeSkillRunner` / `ReviseArtifactFn` / `FakeReviseArtifact` / `invoke_skill` reference in production and tests.

**Code preserved:**
- `claim_ticket` + `JiraClaimer` Protocol — no LLM, untouched.
- `open_pr` + `PrOpener` Protocol — no LLM, untouched.
- `WorktreeBaseliner` — used once in `gate_impl` to compute `git_range`.
- `GateStuckError` + round-cap of 3 + convergence rule.
- `ImplementTicketInput` (including the `confident: bool` field) and `ImplementTicketOutcome`.
- Anderson's `spec_mode`, `plan_mode`, `diff_mode`, `fixer_review_mode` — already agentic post-4.5.
- All Phase 8a test guardrails (pytest-socket, argv-denylist, pytest-subprocess `fp`).

## Per-gate session shape

Every gate's run-once-per-round function has this template:

```python
async def run_<gate>_session(
    *,
    <artifact-relative inputs>,   # brief_path / spec_path / plan_path
    target_repo: Path,
    prior_artifact_path: Path | None,   # None on round 1; previous round's output on round >= 2
    prior_findings: list[Finding] | None,   # None on round 1
    round_num: int,
    llm: LlmClient,
    <extra inputs>,   # worktree, confident (impl only)
) -> Path | None:
    """Spec/plan return the artifact path; impl mutates the worktree."""
    user_prompt = _build_user_prompt(..., prior_artifact_path, prior_findings, round_num)
    return await llm.run_agentic_session(
        system=<GATE>_SYSTEM_PROMPT,
        user=user_prompt,
        cwd=target_repo,   # or worktree for impl
        output_type=_<Gate>Output,
    )
```

Each gate has its own minimal pydantic output model:
- `_SpecSessionOutput(artifact_path: str)` — agent reports back where it wrote the spec.
- `_PlanSessionOutput(artifact_path: str)`.
- `_ImplSessionOutput(summary: str, files_edited: list[str])` — no artifact_path because the worktree IS the artifact.

The session function returns `Path` for spec/plan (parsed from `artifact_path`) and `None` for impl. The orchestrator passes the returned path to the next gate AND to the next round's session_fn as `prior_artifact_path` so the agent can read + edit-in-place. For the impl gate, `prior_artifact_path` is always None — the worktree path is already in scope and `git diff` lets the agent inspect prior-round state directly.

The agent picks the artifact filename itself (typical convention: `<date>-<ticket_key>-<topic>-design.md` for spec, `<date>-<ticket_key>-<topic>.md` for plan — agent reads the ticket from the brief and chooses). The system prompt mentions the target directory; the filename is the agent's discretion.

### Spec gate system prompt (shape)

1. Persona: "You are Smith, producing the implementation spec for ticket {ticket_key} from the brief at `{brief_path}`."
2. Task: "Read the brief. Read the repository's CLAUDE.md hierarchy and relevant code. Write the spec to `docs/superpowers/specs/<date>-<topic>-design.md` (or update the existing one if you're on round ≥ 2)."
3. Tool/skill recommendation: "STRONGLY RECOMMENDED: use `superpowers:brainstorming` for the spec exploration. You may use any other tool or skill that helps."
4. Output discipline: "When done, emit a JSON `_SpecSessionOutput` with the absolute `artifact_path`. The JSON is the LAST thing you write."

### Plan gate system prompt (shape)

Same template, lens on planning: "Read the spec at `{spec_path}`. Write the plan to `docs/superpowers/plans/<date>-<topic>.md`. STRONGLY RECOMMENDED: `superpowers:writing-plans`."

### Impl gate system prompt (shape)

Same template plus:
- "Read the plan at `{plan_path}` and implement it. STRONGLY RECOMMENDED: `superpowers:subagent-driven-development`."
- Quality-check discipline (gated on `confident`):
  - Default: "After your edits, run `./quality-check.sh` via Bash from the worktree root. If it fails, fix and re-run. Iterate until it passes. Only emit the final JSON once `./quality-check.sh` exits 0. If the script is missing, skip this step."
  - Confident: "The user has marked this ticket as confident — trust your edits and skip the `./quality-check.sh` loop. Emit the final JSON once edits are complete."

### Revision rounds (round ≥ 2)

When `prior_findings` is non-empty, the user prompt gains a `## Anderson's findings from round {N-1}` section that lists every high-severity finding with file/line/description. The agent reads its own previous artifact (via the Read tool), revises in place, and emits the same output shape. No separate revision LLM call — the agent owns the revision.

## Reshaped `gate_with_anderson_loop`

```python
SessionFn = Callable[
    [list[Finding] | None, int, Path | None],   # prior_findings, round_num, prior_artifact
    Awaitable[Path | None],
]
BuildReviewInput = Callable[[int], AndersonInput]

async def gate_with_anderson_loop(
    *,
    gate_name: str,
    session_fn: SessionFn,
    build_review_input: BuildReviewInput,
    anderson_factory: AndersonFactory,
) -> Path | None:
    findings: list[Finding] | None = None
    artifact: Path | None = None
    for round_num in range(1, 4):
        artifact = await session_fn(findings, round_num, artifact)
        result = await anderson_factory.invoke(build_review_input(round_num))
        if not isinstance(result, ReviewFindings):
            raise GateStuckError(gate_name, round_num, "non-ReviewFindings ...")
        high_sev = [f for f in result.findings if f.severity == "high"]
        if not high_sev:
            return artifact
        findings = result.findings
    raise GateStuckError(gate_name, 3, f"{len(high_sev)} high-severity ...")
```

The artifact identity is whatever `session_fn` returns. For spec/plan, that's a `Path` that gets threaded back as `prior_artifact` in the next iteration. For impl, it's `None` (the worktree is implicit) and `gate_impl` doesn't need a return value to the caller.

Threading `prior_artifact` as an explicit parameter (rather than via lambda closure) avoids the Python closure-over-loop-variable gotcha and makes the data flow obvious from the helper's signature alone.

## Error handling

| Condition | Outcome |
|---|---|
| `claim_ticket` fails | `ImplementTicketOutcome(result="error", reason="claim failed: ...")` |
| Any gate raises `GateStuckError` | `ImplementTicketOutcome(result="stuck", reason=str(gate_stuck_error))` |
| Anderson returns non-`ReviewFindings` | `GateStuckError` (wrapped) |
| Agent emits invalid JSON for the session output type | `pydantic.ValidationError` bubbles to the daemon's outer error handler |
| Quality-check fails repeatedly inside an impl session (default mode) | Agent's responsibility to keep iterating; if it gives up, Anderson's diff review catches it next round |
| `open_pr` fails | `ImplementTicketOutcome(result="error", reason="pr open failed: ...")` |

Decision: `pydantic.ValidationError` is NOT caught and converted to `GateStuckError`. A malformed-JSON session is a real bug, not a stuck-gate condition, and we want it to bubble visibly.

## Testing strategy

**Per-session test files** (`test_spec_session.py`, `test_plan_session.py`, `test_impl_session.py`):
- Round 1, `prior_findings=None`: user prompt has NO findings section.
- Round ≥ 2, with `prior_findings`: user prompt includes the findings list.
- `session_calls` consumed (not `calls`) — confirms `run_agentic_session`, not `call`.
- Impl session only: assert system prompt mentions `./quality-check.sh` when `confident=False`, and mentions "skip" when `confident=True`.

**Per-gate test files** (`test_spec_gate.py`, `test_plan_gate.py`, `test_impl_gate.py`):
- 1 round, Anderson empty findings → returns artifact (or completes for impl).
- 2 rounds, high-sev → empty → returns after revision.
- 3 rounds, still high-sev → raises `GateStuckError`.
- Anderson returns wrong type → raises `GateStuckError`.

**Integration test** in `test_run.py`:
- Full path: claim → enrich → spec gate → plan gate → impl gate → open_pr, all happy path with scripted `FakeLlmClient.agentic_session_script` (one entry for enrich + one per round per gate).

**Phase 8a guardrails hold** — pytest-socket + argv-denylist + pytest-subprocess `fp` continue to block any external calls leaking through.

## File structure summary

**Create:**
- `src/smith_acp/services/smith_impl/spec_session.py`
- `src/smith_acp/services/smith_impl/plan_session.py`
- `src/smith_acp/services/smith_impl/impl_session.py`
- `src/smith_acp/services/smith_impl/prompts.py`
- `tests/services/smith_impl/test_spec_session.py`
- `tests/services/smith_impl/test_plan_session.py`
- `tests/services/smith_impl/test_impl_session.py`
- `tests/services/smith_impl/test_prompts.py`

**Modify:**
- `src/smith_acp/services/smith_impl/spec_gate.py` (drop skill_runner+reviser; wire to session_fn)
- `src/smith_acp/services/smith_impl/plan_gate.py` (same)
- `src/smith_acp/services/smith_impl/impl_gate.py` (same + keep WorktreeBaseliner)
- `src/smith_acp/services/smith_impl/anderson_loop.py` (rewrite signature)
- `src/smith_acp/services/smith_impl/enrich.py` (call → run_agentic_session)
- `src/smith_acp/services/smith_impl/run.py` (shrink signature)
- All affected tests.
- `src/smith_acp/services/__init__.py` and any other re-exports to drop SkillRunner/ReviseArtifactFn surfaces.

**Delete:**
- `src/smith_acp/shared/skill_runner.py`
- `src/smith_acp/services/smith_impl/revise_artifact.py`
- `tests/shared/test_skill_runner.py`
- `tests/services/smith_impl/test_revise_artifact.py`

**Verify** with: `grep -rn "SkillRunner\|FakeSkillRunner\|ReviseArtifactFn\|FakeReviseArtifact\|invoke_skill" src/ tests/` → zero matches.

## Out of scope (defer to Phase 8c)

- Production `JiraClaimer` (replacing `FakeJiraClaimer` with a real REST/GraphQL implementation).
- Production `PrOpener` (replacing `FakePrOpener` with `gh pr create`).
- Production `WorktreeBaseliner` (replacing the fake with `git merge-base` + branch handling).
- Production `enrich_brief` JIRA integration (the agentic session can grep the repo today; JIRA enrichment via a real ticket fetcher comes in 8c).

## Self-review

**Spec coverage.** Phase 5.5 delivers the holistic gate redesign:
- Each gate is one `run_agentic_session` per round, agent owns judgment, code owns the round-cap loop.
- `SkillRunner` and `ReviseArtifactFn` deleted.
- `enrich_brief` upgraded to `run_agentic_session`.
- Outcome accounting, gate sequencing, error routing stay in code.
- `confident` flag retained with corrected semantics: skip quality-check, never skip planning.

**Agent freedom.** All gate sessions leave `tools` and `plugins` unset; system prompts STRONGLY RECOMMEND skills but never restrict.

**Test isolation.** Every new test uses `FakeLlmClient.agentic_session_script` + `FakeAndersonFactory.register_review` / `register_review_queue`. Phase 8a guardrails are the backstop.

**Type discipline.** Every cross-component message is a pydantic model with `STRICT_CONFIG`. Each session has a typed output model.

**Drift-proof outcome accounting.** Round-cap, convergence rule, gate sequencing, and `ImplementTicketOutcome` shape all live in code — exactly as Phase 4.5 established for smith-fixer.

**Phase 8c readiness.** After 5.5, the smith-impl orchestrator is clean enough that 8c only needs to swap in production implementations of `JiraClaimer`, `PrOpener`, `WorktreeBaseliner`, and a real JIRA-fetcher path for `enrich_brief`. No further architectural changes needed before 8c.
