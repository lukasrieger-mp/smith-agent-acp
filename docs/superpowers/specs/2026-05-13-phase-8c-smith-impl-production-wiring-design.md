# Phase 8c — smith-impl Production Wiring (design spec)

**Status:** approved 2026-05-13
**Predecessor:** Phase 5.5 (smith-impl holistic redesign), Phase 8b (smith-fixer production wiring)

## Goal

Replace the four remaining `Fake*` implementations smith-impl depends on with subprocess-backed production classes:

| Production class | Replaces | Backed by |
|---|---|---|
| `SubprocessPrOpener` | `FakePrOpener` | `gh pr create --draft` |
| `SubprocessWorktreeBaseliner` | `FakeWorktreeBaseliner` | `git merge-base origin/main HEAD` |
| `AcliJiraClaimer` | `FakeJiraClaimer` | `acli jira workitem transition` + `edit` |
| `AcliJiraCandidateFetcher` | `FakeJiraCandidateFetcher` (Phase 6 deferred) | `acli jira workitem search --jql --json` |

Plus a small Phase 5.5 follow-on: extend `_ImplSessionOutput` with `pr_title`/`pr_body` so the agent authors the PR content, and thread those fields up through `gate_impl` → `smith_impl_run` → `pr_opener.open(...)`. After 8c, the daemon can run end-to-end against real JIRA + real GitHub.

## Architectural principles

1. **Subprocess wrappers live alongside their fakes.** Phase 8b convention: `SubprocessGitPusher` lives in the same file as `GitPusher` + `FakeGitPusher`. Phase 8c follows the same pattern.

2. **PR content is agent-authored.** `pr_title` and `pr_body` come from `_ImplSessionOutput`, not from PrOpener-internal string construction. The agent just finished implementing the plan — it has the best context for "what changed" and "how it was tested." Drift-proof OUTCOME ACCOUNTING (round counts, status enum) stays in code, but human-facing CONTENT is the agent's job.

3. **PRs are ALWAYS draft.** `SubprocessPrOpener` hardcodes `--draft`. No config knob, no parameter override. Non-negotiable; see `feedback_smith_acp_always_draft_pr.md` memory. The human un-drafts via the GitHub UI when ready for review.

4. **No retry at the wrapper layer.** Non-zero exit → outcome `success=False` (for the ones that return outcomes) or `RuntimeError` (for `WorktreeBaseliner`, which returns a plain `str`). The orchestrator's round-cap loops are above where retry would matter.

5. **No real network/subprocess calls in tests.** All test files use `pytest-subprocess` `fp.register(...)` to fake invocations. Phase 8a guardrails are the backstop.

## Subprocess command surface (verified against the previous smith-agent repo)

### JIRA via `acli`

| Operation | Command |
|---|---|
| Read ticket labels | `acli jira workitem view --key <KEY> --fields labels --json` |
| Read ticket summary (for PR title — but NOT needed since agent authors title) | `acli jira workitem view --key <KEY> --fields summary --json` |
| Transition status | `acli jira workitem transition --key <KEY> --status "<STATUS>" --yes` |
| Edit labels (REPLACES list; no native add) | `acli jira workitem edit --key <KEY> --labels "<CSV>" --yes` |
| JQL search | `acli jira workitem search --jql "<JQL>" --fields "summary,priority" --json` |

`acli` authenticates via `acli auth login` once at operator-setup time. No JIRA host or token lives in `WatchdogConfig`.

### Git / GitHub

| Operation | Command |
|---|---|
| Compute baseline commit | `git merge-base origin/main HEAD` (in the worktree) → `<baseline>...HEAD` |
| Open PR | `gh pr create --draft --base main --title "<title>" --body "<body>" --label smith-authored` |

`gh` reads `GH_TOKEN` from env. No GitHub creds in `WatchdogConfig`.

## JQL convention (from the old repo's `jira_scan.sh`)

```jql
assignee = currentUser()
  AND status = "<jira_eligible_status>"
  AND sprint in openSprints()
  AND "Story Points" <= <jira_max_story_points>
  AND labels not in (auto-impl-failed, smith-implementing, no-auto-impl)
  AND project = <jira_project_key>
ORDER BY priority DESC, created ASC
```

Constants:
- `jira_eligible_status` — already in `WatchdogConfig` (default `"Ready for Development"`)
- `jira_max_story_points` — **NEW** in `WatchdogConfig` (default `2`, range `1..13`)
- `jira_project_key` — already in `WatchdogConfig`
- Exclusion labels are baked into `AcliJiraCandidateFetcher` as a class default tuple (`auto-impl-failed`, `smith-implementing`, `no-auto-impl`); overridable via constructor.

## Plumbing change: agent-authored PR content

### `_ImplSessionOutput` gains two required fields

```python
class _ImplSessionOutput(BaseModel):
    model_config = STRICT_CONFIG
    summary: str = Field(default="")
    files_edited: list[str] = Field(default_factory=list)
    pr_title: str = Field(..., min_length=1)
    pr_body: str = Field(..., min_length=1)
```

The two new fields are required (no default) — the agent must populate them.

### System prompt addition (impl gate, both default and confident variants)

Append to both `IMPL_SYSTEM_PROMPT_DEFAULT` and `IMPL_SYSTEM_PROMPT_CONFIDENT`:

```
PR content (required fields in your output):
  - pr_title: `[<TICKET-KEY>] <one-line summary>` (e.g.
    "[APP-1234] Add dark mode toggle")
  - pr_body: markdown with at least these sections:
      * **JIRA**: reference to the ticket key
      * **What changed**: bullet list of high-level changes
      * **How it was tested**: enumerate the commands you ran
        (e.g. ./quality-check.sh output, specific test invocations)
      * footer noting Smith generated this draft
```

### Plumbing path

- `run_impl_session(...) -> _ImplSessionOutput` (was `None`).
- `gate_impl(...) -> _ImplSessionOutput` — captures the LAST round's output via a closure list (same pattern `gate_spec`/`gate_plan` use for `prior_artifact`); asserts non-None after the loop returns; returns it.
- `smith_impl_run` stores `impl_output = await gate_impl(...)` and passes `title=impl_output.pr_title, body=impl_output.pr_body` into `pr_opener.open(...)`.
- `PrOpener.open()` Protocol signature gains `title: str, body: str` (alongside the existing `ticket_key`, `branch`, `worktree`, `spec_path`, `plan_path`). `FakePrOpener` accepts them (no behavior change).

### Per-class shape

#### `SubprocessPrOpener` (in `services/smith_impl/pr_opener.py`)

```python
class SubprocessPrOpener:
    async def open(
        self, *, ticket_key: str, branch: str, worktree: Path,
        spec_path: Path, plan_path: Path,
        title: str, body: str,
    ) -> PrOpenOutcome:
        del ticket_key, spec_path, plan_path   # the agent baked these into title/body
        proc = await asyncio.create_subprocess_exec(
            "gh", "pr", "create",
            "--draft",                         # ALWAYS DRAFT — hardcoded
            "--base", "main",
            "--title", title,
            "--body", body,
            "--label", "smith-authored",
            cwd=str(worktree),
            stdout=PIPE, stderr=PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            return PrOpenOutcome(
                success=False,
                error_message=(
                    stderr.decode(errors="replace")
                    or stdout.decode(errors="replace")
                ).strip()[:500],
            )
        pr_url = stdout.decode().strip()       # gh prints the URL to stdout
        return PrOpenOutcome(success=True, pr_url=pr_url)
```

The `branch` kwarg is kept for diagnostic logging; `gh pr create` uses the current worktree branch automatically. We do NOT pass `--head <branch>` explicitly to avoid drift with the local worktree state.

#### `SubprocessWorktreeBaseliner` (in `services/smith_impl/worktree_baseliner.py`)

```python
class SubprocessWorktreeBaseliner:
    async def derive_git_range(self, *, worktree: Path) -> str:
        proc = await asyncio.create_subprocess_exec(
            "git", "merge-base", "origin/main", "HEAD",
            cwd=str(worktree),
            stdout=PIPE, stderr=PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(
                f"git merge-base failed (exit {proc.returncode}): "
                f"{stderr.decode(errors='replace').strip()}"
            )
        baseline = stdout.decode().strip()
        if not baseline:
            raise RuntimeError("git merge-base returned empty output")
        return f"{baseline}...HEAD"
```

`RuntimeError` propagates past `smith_impl_run`'s `try/except GateStuckError` to the daemon's outer worker-exception handler. This is correct — a missing/broken `origin/main` reference is an operator-setup error, not a stuck-gate condition.

#### `AcliJiraClaimer` (in `services/smith_impl/jira_claimer.py`)

```python
class AcliJiraClaimer:
    def __init__(
        self,
        *,
        target_status: str,             # WatchdogConfig.jira_claim_status
        smith_label: str = "smith-implementing",
    ) -> None:
        self._target_status = target_status
        self._smith_label = smith_label

    async def claim(self, *, ticket_key: str) -> ClaimOutcome:
        # 1. Read current labels (for read-modify-write on label add)
        try:
            current_labels = await _read_labels(ticket_key)
        except RuntimeError as e:
            return ClaimOutcome(
                success=False,
                error_message=f"label read failed: {e}",
            )

        # 2. Transition
        rc, _, stderr = await _run_acli(
            "jira", "workitem", "transition",
            "--key", ticket_key,
            "--status", self._target_status,
            "--yes",
        )
        if rc != 0:
            return ClaimOutcome(
                success=False,
                error_message=f"transition failed: {stderr.strip()[:500]}",
            )

        # 3. Add label (idempotent — skip if already present)
        if self._smith_label in current_labels:
            return ClaimOutcome(success=True)
        merged = ",".join([*current_labels, self._smith_label])
        rc, _, stderr = await _run_acli(
            "jira", "workitem", "edit",
            "--key", ticket_key,
            "--labels", merged,
            "--yes",
        )
        if rc != 0:
            return ClaimOutcome(
                success=False,
                error_message=f"label edit failed: {stderr.strip()[:500]}",
            )
        return ClaimOutcome(success=True)
```

#### `AcliJiraCandidateFetcher` (in `watchdog/pollers/jira_candidate_fetcher.py`)

```python
class AcliJiraCandidateFetcher:
    _DEFAULT_EXCLUDED_LABELS = (
        "auto-impl-failed", "smith-implementing", "no-auto-impl",
    )

    def __init__(
        self,
        *,
        project_key: str,
        eligible_status: str,
        max_story_points: int,
        excluded_labels: tuple[str, ...] = _DEFAULT_EXCLUDED_LABELS,
    ) -> None: ...

    async def fetch(self) -> list[str]:
        jql = self._build_jql()
        rc, stdout, stderr = await _run_acli(
            "jira", "workitem", "search",
            "--jql", jql,
            "--fields", "summary,priority",
            "--json",
        )
        if rc != 0:
            raise RuntimeError(
                f"acli search failed (exit {rc}): {stderr.strip()[:500]}"
            )
        items = json.loads(stdout)
        return [item["key"] for item in items]

    def _build_jql(self) -> str:
        excluded = ", ".join(self._excluded_labels)
        return (
            f'assignee = currentUser() '
            f'AND status = "{self._eligible_status}" '
            f'AND sprint in openSprints() '
            f'AND "Story Points" <= {self._max_story_points} '
            f'AND labels not in ({excluded}) '
            f'AND project = {self._project_key} '
            f'ORDER BY priority DESC, created ASC'
        )
```

#### Shared helper: `shared/acli.py`

```python
"""acli — small async wrapper for the Atlassian CLI."""
from __future__ import annotations

import asyncio
import json

_ACLI_BINARY = "acli"


async def _run_acli(*args: str) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        _ACLI_BINARY, *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout_bytes, stderr_bytes = await proc.communicate()
    return (
        proc.returncode or 0,
        stdout_bytes.decode("utf-8", errors="replace"),
        stderr_bytes.decode("utf-8", errors="replace"),
    )


async def _read_labels(ticket_key: str) -> list[str]:
    rc, stdout, stderr = await _run_acli(
        "jira", "workitem", "view",
        "--key", ticket_key,
        "--fields", "labels",
        "--json",
    )
    if rc != 0:
        raise RuntimeError(
            f"acli view failed (exit {rc}): {stderr.strip()[:500]}"
        )
    payload = json.loads(stdout)
    labels = payload.get("fields", {}).get("labels") or []
    if not isinstance(labels, list):
        raise RuntimeError(f"unexpected labels payload: {labels!r}")
    return [str(l) for l in labels]
```

The leading-underscore module-level names (`_run_acli`, `_read_labels`) are intentional: they're internal helpers, but Python lets cross-package imports of underscore-names; the convention signals "callers within smith_acp only — not part of the public API."

## `WatchdogConfig` change

Add one field:

```python
jira_max_story_points: int = Field(default=2, ge=1, le=13)
```

Validation: 1..13 is the standard Fibonacci range. Default `2` matches the old repo's hardcoded threshold.

## Error handling summary

| Failure | Behavior |
|---|---|
| `gh pr create` non-zero exit | `PrOpenOutcome(success=False, error_message=stderr)` → `ImplementTicketOutcome(result="error", reason="pr open failed: ...")` |
| `git merge-base` non-zero / empty output | `RuntimeError` → propagates past `try/except GateStuckError` to daemon outer handler |
| `acli transition` non-zero exit | `ClaimOutcome(success=False, error_message=stderr)` → `ImplementTicketOutcome(result="error", reason="claim failed: ...")` |
| `acli edit --labels` non-zero exit | `ClaimOutcome(success=False, error_message=stderr)` |
| `acli view` (label read) non-zero exit | `ClaimOutcome(success=False, error_message="label read failed: ...")` |
| `acli search` non-zero exit | `RuntimeError` propagates to the watchdog poller, which logs and skips this poll cycle (poller is expected to handle exceptions per Phase 6's design) |
| `acli search` returns malformed JSON | `json.JSONDecodeError` propagates same way |

## Testing strategy

- **One new test file per production class.** Uses `pytest-subprocess` `fp` fixture to register canned `(command, returncode, stdout, stderr)` tuples.
- **Per-class coverage:**
  - happy path
  - non-zero exit returns/raises with stderr included
  - `AcliJiraClaimer` happy path runs THREE acli commands in order (view, transition, edit). Verified via `fp.calls`.
  - `AcliJiraClaimer` label-already-present path runs only TWO acli commands (view, transition; edit skipped).
  - `AcliJiraCandidateFetcher` JQL composition: regex-match the registered command to assert the JQL string contains the project key, status, max-story-points, and excluded labels.
  - `SubprocessPrOpener` ALWAYS has `--draft` in its argv. Test asserts presence; deletion of this line should fail the test.
- **Phase 8a guardrails hold.** No new test bypasses pytest-socket or pytest-subprocess. `argv-denylist` (Phase 8a) catches any leaked `acli`/`gh`/`git` call that misses the `fp.register` shield.
- **`FakePrOpener` test update.** The fake's signature widens to accept `title`/`body`; existing tests pass empty strings or canned values.

## File structure summary

**Create:**
- `src/smith_acp/shared/acli.py`
- `tests/shared/test_acli.py`
- `tests/services/smith_impl/test_subprocess_pr_opener.py`
- `tests/services/smith_impl/test_subprocess_worktree_baseliner.py`
- `tests/services/smith_impl/test_acli_jira_claimer.py`
- `tests/watchdog/pollers/test_acli_jira_candidate_fetcher.py`

**Modify (add production class alongside existing fake):**
- `src/smith_acp/services/smith_impl/pr_opener.py` — add `SubprocessPrOpener`; widen `PrOpener.open()` + `FakePrOpener.open()` signatures.
- `src/smith_acp/services/smith_impl/worktree_baseliner.py` — add `SubprocessWorktreeBaseliner`.
- `src/smith_acp/services/smith_impl/jira_claimer.py` — add `AcliJiraClaimer`.
- `src/smith_acp/watchdog/pollers/jira_candidate_fetcher.py` — add `AcliJiraCandidateFetcher`.
- `src/smith_acp/state/watchdog_config.py` — add `jira_max_story_points` field.
- `src/smith_acp/services/smith_impl/impl_session.py` — `_ImplSessionOutput` gains `pr_title` + `pr_body`; `run_impl_session` returns the typed output instead of `None`.
- `src/smith_acp/services/smith_impl/impl_gate.py` — capture + return `_ImplSessionOutput`; signature `gate_impl(...) -> _ImplSessionOutput`.
- `src/smith_acp/services/smith_impl/run.py` — thread `pr_title` + `pr_body` from `gate_impl` into `pr_opener.open(...)`.
- `src/smith_acp/services/smith_impl/prompts.py` — append PR content instructions to both impl system prompts.
- Existing test files for `impl_session`, `impl_gate`, `run`, `pr_opener` — update to the new signatures.

**Delete:** none.

## Out of scope (deferred)

- Production `enrich_brief` JIRA integration (a dedicated `JiraTicketFetcher` Protocol). The agent can already `acli jira workitem view` inside its session if it needs ticket detail.
- `auto-impl-failed` label management on failure paths (orchestrator-side cleanup logic for stuck/error outcomes).
- `gh label create` idempotent setup of GitHub labels (`smith-authored`, `needs-human-attention`). The deploy/setup playbook is responsible for this; we assume labels exist at runtime.
- `promote_smith_artifacts` (the old repo's stuck-PR artifact-promotion flow).
- JIRA pagination (the JQL is bounded by sprint + status; results should be small).

## Self-review

**Spec coverage.** Every claim from "Goal" maps to a task:
- `SubprocessPrOpener` → T3
- `SubprocessWorktreeBaseliner` → T4
- `AcliJiraClaimer` → T5
- `AcliJiraCandidateFetcher` → T6
- Phase 5.5 plumbing follow-on (`_ImplSessionOutput` extension + thread-through) → T1
- `shared/acli.py` helper → T2
- `jira_max_story_points` config → T6 (bundled with the fetcher that uses it)
- Phase-level review → T7

**Agent freedom preserved.** No new system prompt restricts tools/plugins. The impl prompt's PR-content instructions are STRONGLY RECOMMENDED phrasing, not "you must use only these tools."

**Drift-proof contract.** Outcome accounting (round counts, status enum, `ImplementTicketOutcome` shape) stays in code. Agent-authored content (`pr_title`, `pr_body`) is content, not state.

**ALWAYS-DRAFT invariant.** `SubprocessPrOpener` hardcodes `--draft`. Test asserts presence. Memory `feedback_smith_acp_always_draft_pr` documents the rule.

**Test isolation.** Every new test uses `pytest-subprocess` `fp` fixture. No real `gh`/`acli`/`git` calls. Phase 8a's `argv-denylist` is the backstop.

**Daemon readiness.** After 8c, `smith_impl_run` can be wired with real implementations end-to-end: claim a real JIRA ticket → produce real spec/plan/impl → open a real draft PR. No more `Fake*` dependencies blocking production use.
