# Smith Agent — ACP rebuild design

## Problem

`smith-agent` v1 is a Claude Code plugin built on top of the **agent-teams** substrate. Two days of real use surfaced a class of problem we can no longer patch:

Routing, cap enforcement, role separation, lifecycle decisions, and inter-agent contracts are encoded as **prose the LLM must internalise and obey**. LLMs drift. We've watched it: Smith reaching for the `Agent` tool by reflex, Smith rationalising self-review, Anderson self-terminating, the lead narrating verbosely. Every drift becomes a new "tighten the persona prompt" patch. The patches accumulate; eventually they contradict each other and a quiet drift produces a silently wrong outcome.

Two more issues compound:

- **The lead can't be a managed agent** (agent-teams structural constraint). We can't control its model, system prompt, or context independently of whatever Claude Code session the operator happened to launch.
- **Workers can self-terminate, reach for the wrong tool, and narrate verbosely** — all are LLM-rule-following failures with no code-level enforcement.

The rebuild moves every contract-bearing decision into code and reduces the LLMs to what they're actually good at: writing specs, reviewing diffs, triaging findings. Orchestration, state, caps, escalation, and inter-agent contracts become deterministic mechanisms in a Python daemon — not rules an agent might forget.

## High-level approach

One long-lived daemon (`smith-watchdog`) and three ephemeral worker types (`smith-impl`, `smith-fixer`, `anderson`). All four are ACP-compliant agents per the **BeeAI Agent Communication Protocol** (`acp-sdk` Python library). The daemon is the only one with a stable address. Workers are spawned per-job by the daemon, run their job, return the result via ACP, exit.

The daemon contains **no LLM calls**. Its policy engine is pure Python — type-checked, unit-testable, impossible to drift past. Workers contain LLM calls only inside the focused reasoning tasks they perform (write a spec, review a diff, triage a finding); everything around those calls is enforced code.

```
                        ┌─────────────────────────────┐
                        │ Operator CLI (`smith`)      │
                        │  smith watchdog start       │
                        │  smith implement APP-1234   │
                        │  smith status / abort       │
                        └──────────┬──────────────────┘
                                   │ ACP run (HTTP+JSON, SSE for events)
                                   ▼
        ┌──────────────────────────────────────────────────────┐
        │ smith-watchdog  (long-lived, ACP server on UDS)      │
        │                                                       │
        │   Notification sources (in-process, code-level)       │
        │     • jira poller                                     │
        │     • pr-comments poller (gh GraphQL)                 │
        │     • stop sentinel                                   │
        │                                                       │
        │   Policy engine (pure code — types, no LLM)           │
        │     • cap arithmetic (impl + fixer separately)        │
        │     • round-cap escalation                            │
        │     • dispatch decisions                              │
        │                                                       │
        │   Worker pool                                         │
        │     spawn ────▶ smith-impl   (ephemeral ACP server)   │
        │     spawn ────▶ smith-fixer  (one per round per PR)   │
        │     spawn ────▶ anderson     (one per review request) │
        │                                                       │
        │   State store (pydantic-typed JSON files,             │
        │     in <target>/.smith/state/)                        │
        └──────────────────────────────────────────────────────┘
```

## Project-wide conventions

**Language**: Python 3.12+. **Strict static typing throughout** — types ARE the "encode contracts in code, not prose" discipline applied to data.

- `from __future__ import annotations` everywhere; full annotations on every function signature, including `-> None` for sinks
- `pydantic v2` BaseModel for every ACP message, every config object, every state-file shape. No untyped dicts crossing boundaries.
- `pyright --strict` in CI (faster than mypy, better IDE integration; equivalent rigor)
- `ruff` for lint + format with `ANN`, `RUF`, `TID`, `SIM`, `UP` rule sets
- `dataclasses(frozen=True, slots=True)` where pydantic is overkill (internal value objects)
- `Protocol` for any duck-typed interface (e.g. the worker-spawn contract, the LLM client)
- No `# type: ignore` without an inline reason; no implicit `Optional` (no `x: int = None`)
- `Any` requires an inline comment justifying it
- `uv` for dependency management; `pyproject.toml` is the source of truth

## 1. ACP integration

BeeAI's `acp-sdk` gives us:

1. **Operator-facing API for free** — the `smith` CLI is a standard ACP client. CLI commands map to ACP runs the daemon advertises (`implement-ticket`, `fix-pr`, `abort-run`, `status`).
2. **Standard run lifecycle**: `created → in_progress → completed | failed | canceled`. Status query, cancellation (`DELETE /runs/{id}`), and event streaming (SSE) are protocol primitives.
3. **Capability manifest per agent** — each agent declares name, version, input/output schemas, supported features in code. `smith agents` lists every available run.
4. **SSE streaming for long-running ops** — Smith's pipeline takes minutes; ACP runs natively stream progress events.

Typed message envelopes (excerpt):

```python
class ImplementTicketInput(BaseModel):
    ticket_key: str
    target_repo: Path
    branch: str
    worktree: Path
    dry_run: bool = False
    confident: bool = False

class FixPrRoundInput(BaseModel):
    pr_number: int
    branch: str
    target_repo: Path
    worktree: Path
    dry_run: bool = False

class ReviewRequestInput(BaseModel):
    mode: Literal["spec", "plan", "diff"]
    artifact_ref: str
    target_repo: Path
    round: int

class TriageProposal(BaseModel):
    thread_id: str
    finding_summary: str
    proposed_action: Literal["dismiss-not-applicable", "dismiss-not-worth-it"]
    smith_reasoning: str
    target_repo: Path
    worktree: Path
```

### Process topology

- **Watchdog daemon**: `acp-sdk` `Server` bound to `<target>/.smith/daemon.sock`. Advertises top-level agents `implement-ticket`, `fix-pr` (operator-callable + internally callable), `status` (introspection).
- **Worker subprocess**: when the daemon needs to run a worker, it spawns `python -m smith_acp.worker --kind <kind>`. The worker is itself a tiny `acp-sdk` Server bound to an ephemeral UDS at `/tmp/smith-worker-<uuid>.sock`. Daemon talks to it via httpx's `UnixSocketTransport`. Worker exits on run completion; daemon cleans up the socket.
- **Anderson-from-Smith calls**: smith-impl asks the **daemon** to spawn an Anderson run via ACP. Daemon spawns the anderson worker, returns the run id, Smith streams the result. Worker-pool logic lives in one place.

### Prompt caching

Each worker's system prompt block includes `cache_control` (Agent SDK exposes the flag). The CLAUDE.md content is stable across calls within a worker session and across the same target's worker pool — exactly the workload prompt caching is designed for. One-line flag in the SDK call config per worker.

## 2. The agent services

### 2.1 smith-impl

**ACP manifest**: `name: smith-impl`, `model: claude-opus-4-7`.

**Output**:
```python
class ImplementTicketOutcome(BaseModel):
    result: Literal["success", "stuck", "error"]
    reason: str | None = None
    pr_url: str | None = None
    log_entries: list[LogEntry]
```

**Behaviour**: pure Python orchestrator. Loads the **superpowers plugin into its Agent SDK session** and delegates writing/doing work to the existing skills. Python wraps each gate with the Anderson adversarial-review loop.

```python
async def run(input: ImplementTicketInput, llm: LlmClient, anderson: AndersonFactory) -> ImplementTicketOutcome:
    await claim(input, llm)                                          # JIRA transition + label
    brief_path = await enrich(input, llm)                            # write the brief file
    spec_path = await gate_spec(brief_path, llm, anderson)
    plan_path = await gate_plan(spec_path, llm, anderson)
    await gate_impl(plan_path, input.confident, llm, anderson)
    return await open_pr(input, spec_path, plan_path, llm)
```

Each gate function invokes the relevant superpowers skill, lets it produce the artifact, then runs the Python-side Anderson loop:

```python
async def gate_spec(brief: Path, llm: LlmClient, anderson: AndersonFactory) -> Path:
    spec_path = await llm.invoke_skill("superpowers:brainstorming", input={"brief": brief.read_text()})
    
    for round_num in range(1, 4):
        findings = await anderson(SpecReviewInput(mode="spec", artifact_path=spec_path, round=round_num))
        if not has_high_severity(findings):
            return spec_path
        await revise_artifact(llm, spec_path, findings)   # helper composed from llm.call(...)
    
    raise StuckError("spec gate not converging")
```

Similarly the impl gate delegates to `superpowers:subagent-driven-development`. The 3-round critic logic is a `while` loop in code; the divergence guard is a check on `len(findings) - len(previous_findings) < 0`. No prompt prose telling the LLM "cap at 3 rounds."

**Tools** (Agent SDK config): Read, Write, Edit, NotebookEdit, Bash (with the existing bash-guard rules now enforced as a tool-side filter, not a hook), Grep, Glob, WebFetch.

**System prompt**: composed in code from a base template + target repo's CLAUDE.md hierarchy (see §4).

### 2.2 smith-fixer

**ACP manifest**: `name: smith-fixer`, `model: claude-opus-4-7`.

**Output**:
```python
class FixerOutcome(BaseModel):
    result: Literal["converged", "continuing", "stuck", "degenerate", "error"]
    reason: str | None = None
    fix_count: int = 0
    dismiss_count: int = 0
    escalations: list[ThreadEscalation] = []
```

**Behaviour**: one round only — no in-process loop. Fetches threads, calls Claude with a triage-classifier prompt for each finding, validates dismissals via Anderson, applies fixes, runs quality-check, pushes, returns. The 4-way outcome matrix is a typed tuple match:

```python
match (fix_count, push_succeeded):
    case (0, _) if dismiss_count > 0:   return FixerOutcome(result="converged", ...)
    case (n, True) if n > 0:            return FixerOutcome(result="continuing", ...)
    case (n, False) if n > 0:           return FixerOutcome(result="stuck", ...)
    case (0, _):                        return FixerOutcome(result="degenerate", ...)
```

Convergence cleanup (summary comment + state file delete) is a function the fixer calls before returning the `converged` outcome — not "the LLM remembers to call this."

### 2.3 anderson — single service, multiple modes

In smith-agent v1, anderson-impl and anderson-fixer were separate persona files. Here they collapse to one ACP agent that branches on input type. Mode-specific behaviour lives in dedicated Python functions, not "the persona mentally switches lenses."

**ACP manifest**: `name: anderson`, `model: claude-opus-4-7`.

**Input** — discriminated union:
```python
class SpecReviewInput(BaseModel):
    mode: Literal["spec"]; artifact_path: Path; target_repo: Path; round: int

class PlanReviewInput(BaseModel):
    mode: Literal["plan"]; artifact_path: Path; target_repo: Path; round: int

class DiffReviewInput(BaseModel):
    mode: Literal["diff"]; git_range: str; target_repo: Path; worktree: Path; round: int

class TriageInput(BaseModel):
    mode: Literal["triage"]
    thread_id: str
    finding_summary: str
    proposed_action: Literal["dismiss-not-applicable", "dismiss-not-worth-it"]
    smith_reasoning: str
    target_repo: Path
    worktree: Path

AndersonInput = SpecReviewInput | PlanReviewInput | DiffReviewInput | TriageInput
```

**Output** — also discriminated:
```python
class ReviewFindings(BaseModel):
    mode: Literal["review"]
    findings: list[Finding]    # severity, confidence, location, issue, suggestion — all typed

class TriageDecision(BaseModel):
    mode: Literal["triage"]
    decision: Literal["drop", "hold", "escalate"]
    reason: str

AndersonOutput = ReviewFindings | TriageDecision
```

**Behaviour**: one ACP run = one review or one triage decision. The system prompt is mode-specific — assembled in code from a base + the relevant lens (spec lenses, diff lenses, etc.) + the target's CLAUDE.md for diff/triage modes. The `confidence >= 80` filter is a Python post-processing step on the LLM's raw findings, not a rule the LLM might forget. Empty findings is a valid output; we no longer need to prompt-engineer Anderson against "inventing findings to look thorough" — the typed-output contract just accepts an empty list.

**No `TeammateIdle` hook needed**: workers are spawn-per-job, they exit when done, the daemon's worker-pool handles lifecycle.

### 2.4 The watchdog daemon (non-LLM)

Pure Python. Policy engine, dispatcher, state store, poller tasks. Detailed in §5.

## 3. State model

Everything that crosses the daemon ↔ disk boundary is a pydantic model. Disk format is JSON for human inspection; reads and writes go through a typed `StateStore` with atomic rename semantics. **No raw `jq` from outside the daemon.**

### On-disk layout per target repo

```
<target_repo>/.smith/
├── config.json                          ← WatchdogConfig
├── state/
│   ├── active_smiths.json               ← ActiveSmiths (cap accounting)
│   ├── watchdog-mode                    ← single token: "full" | "pr-only"
│   ├── pr_fix_rounds/
│   │   └── pr-<N>.json                  ← PrFixRound, one per PR
│   ├── pr_comments/
│   │   ├── pr-<N>.json                  ← MonitorThreadCache, one per PR
│   │   ├── cadence.json                 ← MonitorCadence
│   │   └── kick                         ← empty marker file
│   └── notifications.jsonl              ← append-only typed event log
├── briefs/
│   └── <ticket>-brief.md                ← per-ticket worker artifact
├── daemon.sock                          ← ACP UDS endpoint (runtime)
├── daemon.pid                           ← daemon PID (runtime)
├── daemon.log                           ← JSONL structured log (runtime)
└── worker-sockets/                      ← ephemeral worker UDS
```

### Typed schemas

```python
class WatchdogConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    
    target_repo: Path
    max_concurrent_impl_smiths: int = Field(default=2, ge=1, le=10)
    max_concurrent_fixer_smiths: int = Field(default=2, ge=1, le=10)
    max_fix_rounds: int = Field(default=5, ge=1, le=20)
    jira_project_key: str
    jira_story_points_field: str = "customfield_10026"
    jira_sprint_field: str = "customfield_10020"
    jira_eligible_status: str = "Ready for Development"
    jira_claim_status: str = "In Progress"
    polling_minutes: int = Field(default=30, ge=1, le=1440)

class ActiveSmithPair(BaseModel):
    smith_name: str
    role: Literal["impl", "fixer"]
    subject: str
    run_id: str
    started_at: datetime
    worker_socket: Path | None = None

class ActiveSmiths(BaseModel):
    pairs: list[ActiveSmithPair] = Field(default_factory=list)
    def count(self, role: Literal["impl", "fixer"] | None = None) -> int: ...
    def has_subject(self, subject: str) -> bool: ...
    def add(self, pair: ActiveSmithPair) -> None: ...
    def remove_by_name(self, smith_name: str) -> None: ...

class PrFixRound(BaseModel):
    pr_number: int
    rounds: int = 0
    fix_total: int = 0
    dismiss_total: int = 0
    augment_trigger_count: int = 0
    first_round_at: datetime
    last_round_at: datetime

class MonitorCadence(BaseModel):
    quiet_cycles: int = 0
    interval_seconds: int = 60
    last_emit_at: datetime | None = None

class MonitorThreadCache(BaseModel):
    pr_number: int
    unresolved_thread_ids: list[str]
    last_polled_at: datetime

class Notification(BaseModel):
    type: Literal["jira.new_candidates", "pr.new_comments", "stop.requested", "stop.lifted"]
    received_at: datetime
    payload: NotificationPayload    # discriminated union per type
```

### StateStore

```python
class StateStore:
    """All disk I/O goes through here. Atomic writes via tmp+rename."""
    
    def __init__(self, target_repo: Path) -> None:
        self._root = target_repo / ".smith"
        self._state = self._root / "state"
    
    def load_active_smiths(self) -> ActiveSmiths:
        path = self._state / "active_smiths.json"
        if not path.exists():
            return ActiveSmiths()
        return ActiveSmiths.model_validate_json(path.read_text())
    
    def save_active_smiths(self, value: ActiveSmiths) -> None:
        path = self._state / "active_smiths.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(value.model_dump_json(indent=2))
        tmp.replace(path)
    
    def append_notification(self, event: Notification) -> None:
        path = self._state / "notifications.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(event.model_dump_json() + "\n")
    
    # … parallel typed accessors for every state type
```

### Worktree path resolution

The whole class of worktree-path bug that bit smith-agent v1 (`git rev-parse --show-toplevel` returning the worktree path) **cannot occur** here. The daemon resolves the target repo path **once at startup** from its config (`WatchdogConfig.target_repo`) and passes that explicit path into every worker via the ACP input message (`target_repo: Path`). Workers don't infer their target from cwd; they use the absolute path the daemon gave them. `git rev-parse` calls become tool-internal details, not orchestration primitives.

### Multiple targets (v1 scope: one daemon per target)

The daemon's socket lives at `<target>/.smith/daemon.sock`. The `smith` CLI finds it by walking up from cwd to the nearest `.smith/daemon.sock`. To manage multiple target repos, run multiple daemons. No `--target` flag needed; cwd-derived discovery is sufficient.

V2 (deferred): one daemon serving multiple targets, with a target selector in each ACP request.

## 4. CLAUDE.md handling

The watchdog daemon **never loads CLAUDE.md** — it has no LLM calls. Smith and Anderson workers DO need it (target-repo Kotlin conventions, build commands, branch policy, dependency rules), and they get it via explicit hierarchical loading in code.

```python
class ClaudeMdContext(BaseModel):
    model_config = ConfigDict(frozen=True)
    sources: list[ClaudeMdSource]
    rendered: str

class ClaudeMdSource(BaseModel):
    model_config = ConfigDict(frozen=True)
    path: Path
    content: str
    is_local: bool                    # true for *.local.md gitignored files

def load_claude_md_hierarchy(*, worktree: Path, target_repo: Path) -> ClaudeMdContext:
    """
    Walk from `worktree` up to (and including) `target_repo`, collecting
    CLAUDE.md and CLAUDE.local.md in hierarchy order.
    
    Stops at `target_repo`. Does NOT ascend into the user's home directory.
    
    Order (most-general first, most-specific last):
      <target>/CLAUDE.md
      <target>/CLAUDE.local.md
      <target>/subdir1/CLAUDE.md
      … (walk down toward worktree)
      <worktree>/CLAUDE.md
      <worktree>/CLAUDE.local.md
    """
    ...
```

### Per-worker context map

| Worker | CLAUDE.md hierarchy | Why |
|---|---|---|
| smith-impl | ✓ from worktree → target | Writes code; needs all conventions. |
| smith-fixer | ✓ from worktree → target | Edits code; same conventions. |
| anderson (spec mode) | ✓ from target only | Spec is repo-architectural. |
| anderson (plan mode) | ✓ from target only | Same. |
| anderson (diff mode) | ✓ from worktree → target | Reviews actual code. |
| anderson (triage mode) | ✓ from worktree → target | Reads code at cited line. |
| watchdog daemon | ✗ never | Pure orchestration. |

### Not replicated

- **Home-directory `~/.claude/CLAUDE.md`** — operator-personal layer. The daemon is a service; injecting operator preferences into Smith's system prompt would couple Smith to a particular operator's setup. If a deployment ever needs operator context, it goes in `WatchdogConfig.additional_system_prompt: str` as an explicit field.
- **CLAUDE.md `@import` syntax**: not in v1. Log a warning and skip the import directive. Flag for future.

## 5. Concurrency, caps, escalation policy

The watchdog's policy engine is a small Python module of pure functions returning typed decisions — exhaustively pattern-matchable, trivially unit-testable, impossible to drift past.

### Decision types

```python
class Dispatch(BaseModel):
    model_config = ConfigDict(frozen=True)
    role: Literal["impl", "fixer"]
    subject: str
    smith_name: str
    worker_input: ImplementTicketInput | FixPrRoundInput

class Skip(BaseModel):
    model_config = ConfigDict(frozen=True)
    reason: str

class Escalate(BaseModel):
    model_config = ConfigDict(frozen=True)
    pr_number: int
    label: str = "needs-human-attention"
    summary_comment: str

Decision: TypeAlias = Dispatch | Skip | Escalate
```

### Policy functions

```python
def evaluate_jira_candidates(
    candidates: Sequence[str],
    active: ActiveSmiths,
    config: WatchdogConfig,
    watchdog_mode: Literal["full", "pr-only"],
    stop_active: bool,
) -> Decision:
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
                worker_input=build_impl_input(ticket, config),
            )
    return Skip(reason="all candidates already in flight")


def evaluate_pr_comments(
    pr_number: int,
    branch: str,
    active: ActiveSmiths,
    rounds: PrFixRound | None,
    config: WatchdogConfig,
    stop_active: bool,
) -> Decision:
    if stop_active:
        return Skip(reason="stopped")
    if active.has_subject(str(pr_number)):
        return Skip(reason="fixer already on this PR")
    
    fixer_count = active.count(role="fixer")
    if fixer_count >= config.max_concurrent_fixer_smiths:
        return Skip(reason=f"fixer cap {fixer_count}/{config.max_concurrent_fixer_smiths}")
    
    current_rounds = rounds.rounds if rounds else 0
    if current_rounds >= config.max_fix_rounds:
        return Escalate(
            pr_number=pr_number,
            summary_comment=render_escalation_comment(pr_number, current_rounds, config),
        )
    
    return Dispatch(
        role="fixer",
        subject=str(pr_number),
        smith_name=f"smith-fixer-pr-{pr_number}",
        worker_input=build_fixer_input(pr_number, branch, config),
    )
```

No I/O, no LLM. The dispatcher (which DOES do I/O) executes the typed decision:

```python
async def handle_pr_comments_notification(n: PrCommentsNotification) -> None:
    decision = policy.evaluate_pr_comments(
        pr_number=n.pr_number,
        branch=n.branch,
        active=store.load_active_smiths(),
        rounds=store.load_pr_fix_round(n.pr_number),
        config=config,
        stop_active=daemon_state.stop_active,
    )
    
    match decision:
        case Skip(reason):
            log.info("pr-comments dispatch skipped", pr=n.pr_number, reason=reason)
        case Escalate() as e:
            await github.add_pr_label(e.pr_number, e.label)
            await github.post_pr_comment(e.pr_number, e.summary_comment)
        case Dispatch() as d:
            await worker_pool.spawn(d)
```

The `match` is exhaustive — pyright flags any new variant of `Decision` that isn't handled.

### Kill switch

`stop_active` lives in the daemon's in-memory state, toggled by the stop-sentinel file watcher. `touch .smith/STOP` sets it; `rm` clears. Checked at the top of every policy function.

### Round counter writes

The fixer's typed outcome applies to the round counter via a pure transform:

```python
def apply_fixer_outcome(
    current: PrFixRound | None,
    outcome: FixerOutcome,
    pr_number: int,
    now: datetime,
) -> PrFixRound:
    base = current or PrFixRound(pr_number=pr_number, first_round_at=now, last_round_at=now)
    return base.model_copy(update={
        "rounds": base.rounds + 1,
        "fix_total": base.fix_total + outcome.fix_count,
        "dismiss_total": base.dismiss_total + outcome.dismiss_count,
        "augment_trigger_count": base.augment_trigger_count + (1 if outcome.result == "continuing" else 0),
        "last_round_at": now,
    })
```

Frozen pydantic + `model_copy(update=…)` gives immutable transformations. Dispatcher writes the result via the StateStore.

## 6. Operator UX — the `smith` CLI

`smith` is a `typer`-based CLI that speaks ACP to the daemon. Every command is a typed function signature; help is generated. Discovery is automatic (cwd-up walk for the nearest `.smith/daemon.sock`).

### Command surface

```
smith watchdog start [--target PATH] [--pr-only] [--foreground]
smith watchdog stop
smith watchdog status
smith watchdog restart

smith implement <TICKET> [--dry-run] [--confident] [--follow]
smith fix <PR> [--follow]
smith abort <SUBJECT>

smith list-active
smith logs [--follow] [--since TIME]
smith agents
smith config get <KEY>
smith config set <KEY> <VALUE>
smith doctor
```

### Daemon lifecycle

- **Start**: forks a child, parent waits up to 5s for the child to bind the socket and write `.smith/daemon.pid`. If the child fails, parent reports stderr.
- **Stop**: reads `.smith/daemon.pid`, sends SIGTERM, waits up to 30s for clean exit (daemon drains active runs by cancelling each worker, removes socket+pid). Timeout → SIGKILL; next start cleans up stale files.
- **Crash recovery**: on `watchdog start`, the daemon checks for stale pid/sock, purges entries in `active_smiths.json` whose worker PIDs are gone.

### What replaces v1's `watchdog-mode` sentinel file

The daemon being **running** IS "armed". Stop the daemon → disarmed. Mode (`full` vs `pr-only`) is a launch flag, persisted in the daemon's in-memory state for its lifetime. No SessionStart hook — there are no sessions.

### What replaces v1's `/smith:abort`

`smith abort <SUBJECT>` resolves to a run_id via `active_smiths`, then `DELETE /runs/{id}` against the daemon. Daemon forwards cancellation to the worker via the worker's ACP endpoint, awaits clean exit, removes the entry.

## 7. Type discipline and testing

### Tooling

```toml
[project]
name = "smith-acp"
requires-python = ">=3.12"
dependencies = [
    "pydantic>=2.7",
    "acp-sdk",
    "claude-agent-sdk",
    "typer",
    "httpx",
    "watchfiles",
    "structlog",
]

[dependency-groups]
dev = ["pyright>=1.1.380", "ruff>=0.6", "pytest>=8", "pytest-asyncio>=0.24", "pytest-cov", "respx", "freezegun"]

[tool.pyright]
include = ["src/smith_acp", "tests"]
typeCheckingMode = "strict"
reportMissingTypeStubs = "error"

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "ANN", "RUF", "TID", "SIM", "UP"]
```

### Test layers

| Layer | What we test | How |
|---|---|---|
| Policy engine (pure functions) | Every branch of every match | `pytest`, no fixtures |
| State transformations (pure) | Outcome → counter delta, hierarchy ordering | `pytest` + frozen pydantic |
| StateStore (I/O) | Atomic rename, missing files, validation errors on schema skew | `pytest` + `tmp_path` |
| ACP message validation | Discriminated unions, validation errors | `pytest` + pydantic |
| Daemon integration | In-process daemon, real ACP runs, FakeLlmClient | `pytest-asyncio` |
| Worker orchestration | Gate sequencing, outcome shape, anderson invocations | FakeLlmClient + FakeSkillRunner |
| End-to-end live | Real ticket against sandbox | gated, not in CI |

### Stubbing the LLM

We test "given an LLM response of shape X, does Smith do the right Python thing." LLM quality is an eval problem, out of v1 testing scope. Calls go through:

```python
class LlmClient(Protocol):
    async def call(
        self, *, system: str, user: str, output_type: type[T], tools: list[Tool] = [],
    ) -> T: ...
    async def invoke_skill(self, name: str, *, input: dict[str, Any]) -> Path: ...

class FakeLlmClient:
    """Returns pre-canned responses keyed by prompt fragment."""
    
    def __init__(self, script: list[tuple[str, BaseModel | Path]]) -> None: ...
```

A `FakeSkillRunner` records `(skill_name, input)` and returns canned artifact paths for skill-invocation tests.

### Coverage targets

- Pure functions (policy, state transforms): 100% branch coverage
- StateStore + adapters: ~90%
- Worker orchestration: every match arm, every error branch
- Daemon integration: smoke tests of each ACP run flow

### Not in v1

- Eval suites for LLM output quality
- Property-based testing (Hypothesis) of the policy engine
- Daemon load testing

## 8. Phased migration

Each phase ships software that's runnable and testable in isolation. Every phase's deliverable lives on `main` and works.

### Phase 0 — skeleton (~half day)

- `uv init`, `pyproject.toml`, `src/smith_acp/` layout
- One CI round-trip: `uv sync && uv run pyright && uv run ruff check && uv run pytest`
- `smith --help` works (empty Typer app)

### Phase 1 — foundation, pure code (~2 days)

```
src/smith_acp/
├── protocol/messages.py
├── state/types.py
├── state/store.py
├── watchdog/policy.py
├── shared/claude_md.py
└── shared/llm.py        ← LlmClient Protocol + FakeLlmClient + FakeSkillRunner
```

100% branch coverage on the policy engine; comprehensive unit tests across the phase. No LLM, no daemon.

### Phase 2 — ACP daemon with stub workers (~2 days)

- `acp-sdk` server bound to `<target>/.smith/daemon.sock`
- Worker subprocess plumbing (spawn, ACP-over-UDS, cleanup)
- Stub workers return canned outcomes — exercise ACP run lifecycle, state writes, cancellation
- `AnthropicLlmClient` lands but isn't wired into workers yet
- CLI: `watchdog start/stop/status/restart`, `list-active`, `logs`, `agents`, `doctor`
- Integration tests: in-process daemon, real ACP runs, assert state effects

**Deliverable**: `smith watchdog start && smith implement APP-1234 --follow` returns a stub outcome with the right shape and updates active_smiths.

### Phase 3 — Anderson worker (~2 days)

```
src/smith_acp/services/anderson/
├── agent.py        ← subprocess entry; ACP server bound to ephemeral UDS
├── prompts.py
└── modes/{spec,plan,diff,triage}.py
```

Unit tests with FakeLlmClient for each mode. Integration test: daemon spawns anderson, anderson processes synthetic review, returns findings.

**Deliverable**: `smith` runs an Anderson review end-to-end against a real artifact in a tmp repo.

### Phase 4 — smith-fixer worker (~2 days)

```
src/smith_acp/services/smith_fixer/
├── agent.py
├── prompt.py
├── triage.py
├── apply.py
└── pr.py
```

Unit tests with FakeLlmClient + FakeAndersonClient. Outcome-matrix exercised end-to-end.

**Deliverable**: smith-fixer handles a synthetic PR with mock review threads, produces the correct outcome per scenario.

### Phase 5 — smith-impl worker (~2 days)

```
src/smith_acp/services/smith_impl/
├── agent.py
├── prompt.py
├── claim.py
├── enrich.py
├── pipeline/
│   ├── spec_gate.py        ← invokes superpowers:brainstorming
│   ├── plan_gate.py        ← invokes superpowers:writing-plans
│   └── impl_gate.py        ← invokes superpowers:subagent-driven-development
└── open_pr.py
```

Each gate invokes the existing superpowers skill via the Agent SDK plugin loader, with Python-side Anderson loops between gates. Significantly smaller than a from-scratch port because we leverage existing tested skills.

**Deliverable**: smith-impl implements a tiny synthetic ticket end-to-end (spec → plan → impl → PR).

### Phase 6 — pollers (~1 day)

```
src/smith_acp/watchdog/pollers/
├── jira.py
├── pr_comments.py        ← cadence (60s/30min), backoff, kick file
└── stop_sentinel.py
```

Run as async tasks in the daemon, emit typed notifications.

**Deliverable**: daemon detects new JIRA candidates and PR comments without operator intervention.

### Phase 7 — CLI rounded out (~half day)

Flesh out `smith implement / fix / abort / doctor / config get/set`. Several were stubbed in Phase 2.

### Phase 8 — parity verification (~1-2 days)

Run the same JIRA ticket through smith-agent v1 and smith-acp. Diff outcomes. Address gaps.

### Phase 9 — flip the switch (~half day)

Stop using smith-agent's CC plugin loading; `smith watchdog start` becomes the canonical entry. smith-agent's repo stays on GitHub as historical reference.

### Total

~12-13 days focused work, ~2-3 weeks calendar. Phases 3-5 are the longest; Phase 5 is shorter than originally planned because we delegate to existing superpowers skills.

### Not shipped in v1

- Multi-target daemon (one daemon serving many target repos)
- Eval suites for LLM output quality
- systemd / launchd unit files
- Network-accessible daemon endpoint (UDS only)
- CLAUDE.md `@import` directive support
