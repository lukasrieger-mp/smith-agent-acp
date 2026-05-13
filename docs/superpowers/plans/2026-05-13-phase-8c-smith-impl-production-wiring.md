# Phase 8c — smith-impl Production Wiring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the four remaining `Fake*` implementations smith-impl depends on with subprocess-backed production classes (gh, git merge-base, acli), and extend `_ImplSessionOutput` so the agent authors the PR title + body.

**Architecture:** Each production class wraps `asyncio.create_subprocess_exec`, lives in the same file as its Protocol + Fake (Phase 8b convention), and is tested via `pytest-subprocess` `fp.register(...)`. PR content (title + body) becomes agent-authored fields on `_ImplSessionOutput` and is threaded through `gate_impl` → `smith_impl_run` → `pr_opener.open(...)`. `SubprocessPrOpener` hardcodes `--draft`.

**Tech Stack:** Python 3.13, pydantic, `asyncio.create_subprocess_exec`, `pytest-subprocess` (Phase 8a guardrail), pytest-asyncio.

**Spec:** `docs/superpowers/specs/2026-05-13-phase-8c-smith-impl-production-wiring-design.md`

---

## File structure summary

**Create:**
- `src/smith_acp/shared/acli.py` — `_run_acli`, `_read_labels`
- `tests/shared/test_acli.py`
- `tests/services/smith_impl/test_subprocess_pr_opener.py`
- `tests/services/smith_impl/test_subprocess_worktree_baseliner.py`
- `tests/services/smith_impl/test_acli_jira_claimer.py`
- `tests/watchdog/pollers/test_acli_jira_candidate_fetcher.py`

**Modify:**
- `src/smith_acp/services/smith_impl/impl_session.py` — `_ImplSessionOutput` gains `pr_title`/`pr_body`; `run_impl_session` returns the typed output (was `None`)
- `src/smith_acp/services/smith_impl/impl_gate.py` — capture + return `_ImplSessionOutput`; signature now `-> _ImplSessionOutput`
- `src/smith_acp/services/smith_impl/run.py` — thread `pr_title` + `pr_body` from gate_impl into pr_opener
- `src/smith_acp/services/smith_impl/prompts.py` — append PR content instruction to both impl system prompts
- `src/smith_acp/services/smith_impl/pr_opener.py` — `PrOpener.open()` Protocol + `FakePrOpener.open()` gain `title: str, body: str`; add `SubprocessPrOpener`
- `src/smith_acp/services/smith_impl/worktree_baseliner.py` — add `SubprocessWorktreeBaseliner`
- `src/smith_acp/services/smith_impl/jira_claimer.py` — add `AcliJiraClaimer`
- `src/smith_acp/watchdog/pollers/jira_candidate_fetcher.py` — add `AcliJiraCandidateFetcher`
- `src/smith_acp/state/watchdog_config.py` — add `jira_max_story_points`
- Existing test files for `impl_session`, `impl_gate`, `run`, `test_smith_impl_run` integration — update for new signatures

**Delete:** none.

---

## Tasks

### Task 1: `_ImplSessionOutput` + plumbing for agent-authored PR content

**Files:**
- Modify: `src/smith_acp/services/smith_impl/impl_session.py`
- Modify: `src/smith_acp/services/smith_impl/impl_gate.py`
- Modify: `src/smith_acp/services/smith_impl/run.py`
- Modify: `src/smith_acp/services/smith_impl/prompts.py`
- Modify: `src/smith_acp/services/smith_impl/pr_opener.py`
- Modify: `tests/services/smith_impl/test_impl_session.py`
- Modify: `tests/services/smith_impl/test_impl_gate.py`
- Modify: `tests/services/smith_impl/test_run.py`
- Modify: `tests/services/smith_impl/test_pr_opener.py` (or similar — confirm path)

- [ ] **Step 1: Extend `_ImplSessionOutput`**

In `src/smith_acp/services/smith_impl/impl_session.py`, replace the `_ImplSessionOutput` class with:

```python
class _ImplSessionOutput(BaseModel):
    """Smith's reply from one impl session."""
    model_config = STRICT_CONFIG

    summary: str = Field(default="")
    files_edited: list[str] = Field(default_factory=lambda: [])
    pr_title: str = Field(..., min_length=1)
    pr_body: str = Field(..., min_length=1)
```

- [ ] **Step 2: Have `run_impl_session` return the typed output**

In the same file, change the function signature and add `return output`:

```python
async def run_impl_session(
    *,
    plan_path: Path,
    ticket_key: str,
    worktree: Path,
    confident: bool,
    prior_findings: list[Finding] | None,
    round_num: int,
    llm: LlmClient,
) -> _ImplSessionOutput:
    """Run one round of Smith's impl session. The worktree IS the artifact."""
    system = (
        IMPL_SYSTEM_PROMPT_CONFIDENT if confident else IMPL_SYSTEM_PROMPT_DEFAULT
    )
    user_prompt = build_impl_user_prompt(
        plan_path=plan_path,
        worktree=worktree,
        ticket_key=ticket_key,
        prior_findings=prior_findings,
        round_num=round_num,
    )
    return await llm.run_agentic_session(
        system=system,
        user=user_prompt,
        cwd=worktree,
        output_type=_ImplSessionOutput,
    )
```

- [ ] **Step 3: Append PR-content instruction to impl system prompts**

In `src/smith_acp/services/smith_impl/prompts.py`, append this block to both `IMPL_SYSTEM_PROMPT_DEFAULT` and `IMPL_SYSTEM_PROMPT_CONFIDENT` (between the existing body and the final closing triple-quote):

```
PR content (required fields in your output):
  - pr_title: `[<TICKET-KEY>] <one-line summary>` — e.g.
    "[APP-1234] Add dark mode toggle"
  - pr_body: markdown with at least these sections:
      * **JIRA**: reference to the ticket key
      * **What changed**: bullet list of high-level changes
      * **How it was tested**: enumerate the commands you ran
        (e.g. ./quality-check.sh output, specific test invocations)
      * footer noting Smith generated this draft
```

The placement: insert this block just before the existing `When done, emit a single JSON _ImplSessionOutput ...` line in each prompt.

- [ ] **Step 4: Rewire `gate_impl` to capture + return `_ImplSessionOutput`**

Replace `src/smith_acp/services/smith_impl/impl_gate.py` with:

```python
"""gate_impl — drive run_impl_session through Anderson's diff-review loop.

git_range is computed ONCE before the loop (the baseline doesn't shift
between revision rounds within the same worktree).
"""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import AndersonInput, DiffReviewInput, Finding
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.impl_session import (
    _ImplSessionOutput,
    run_impl_session,
)
from smith_acp.services.smith_impl.worktree_baseliner import WorktreeBaseliner
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient


async def gate_impl(
    *,
    plan_path: Path,
    ticket_key: str,
    target_repo: Path,
    worktree: Path,
    confident: bool,
    llm: LlmClient,
    anderson_factory: AndersonFactory,
    baseliner: WorktreeBaseliner,
) -> _ImplSessionOutput:
    """Implement the plan; Anderson reviews the diff; iterate up to 3 rounds."""
    git_range = await baseliner.derive_git_range(worktree=worktree)
    captured: list[_ImplSessionOutput | None] = [None]

    async def session_fn(
        prior_findings: list[Finding] | None,
        round_num: int,
        prior_artifact: Path | None,
    ) -> None:
        del prior_artifact
        output = await run_impl_session(
            plan_path=plan_path,
            ticket_key=ticket_key,
            worktree=worktree,
            confident=confident,
            prior_findings=prior_findings,
            round_num=round_num,
            llm=llm,
        )
        captured[0] = output
        return None

    def build_input(round_num: int) -> AndersonInput:
        return DiffReviewInput(
            mode="diff",
            git_range=git_range,
            target_repo=target_repo,
            worktree=worktree,
            round=round_num,
        )

    await gate_with_anderson_loop(
        gate_name="impl",
        session_fn=session_fn,
        build_review_input=build_input,
        anderson_factory=anderson_factory,
    )
    assert captured[0] is not None, "impl gate produced no session output"
    return captured[0]
```

- [ ] **Step 5: Widen `PrOpener.open()` Protocol signature**

In `src/smith_acp/services/smith_impl/pr_opener.py`, change the Protocol:

```python
class PrOpener(Protocol):
    async def open(
        self,
        *,
        ticket_key: str,
        branch: str,
        worktree: Path,
        spec_path: Path,
        plan_path: Path,
        title: str,
        body: str,
    ) -> PrOpenOutcome: ...
```

And update `FakePrOpener.open()` to accept the same signature (add `title: str, body: str` to the kwargs; the body is unused inside the fake — `del title, body` to silence pyright):

```python
async def open(
    self,
    *,
    ticket_key: str,
    branch: str,
    worktree: Path,
    spec_path: Path,
    plan_path: Path,
    title: str,
    body: str,
) -> PrOpenOutcome:
    del ticket_key, branch, worktree, spec_path, plan_path, title, body
    if self._next_failure is not None:
        msg = self._next_failure
        self._next_failure = None
        return PrOpenOutcome(success=False, error_message=msg)
    url = self._next_url or self._DEFAULT_URL
    self._next_url = None
    return PrOpenOutcome(success=True, pr_url=url)
```

- [ ] **Step 6: Thread `pr_title`/`pr_body` from `gate_impl` into `pr_opener.open()` in `smith_impl_run`**

In `src/smith_acp/services/smith_impl/run.py`, change the `gate_impl` call site to capture its output, and update the `open_pr` call site to forward title/body:

```python
        impl_output = await gate_impl(
            plan_path=plan_path,
            ticket_key=input.ticket_key,
            target_repo=input.target_repo,
            worktree=input.worktree,
            confident=input.confident,
            llm=llm,
            anderson_factory=anderson_factory,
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
        title=impl_output.pr_title,
        body=impl_output.pr_body,
    )
```

- [ ] **Step 7: Update `open_pr` to accept and forward title/body**

In `src/smith_acp/services/smith_impl/open_pr.py`, add `title: str, body: str` to the signature and pass through to `opener.open(...)`:

```python
async def open_pr(
    *,
    ticket_key: str,
    branch: str,
    worktree: Path,
    spec_path: Path,
    plan_path: Path,
    opener: PrOpener,
    title: str,
    body: str,
) -> PrOpenOutcome:
    return await opener.open(
        ticket_key=ticket_key,
        branch=branch,
        worktree=worktree,
        spec_path=spec_path,
        plan_path=plan_path,
        title=title,
        body=body,
    )
```

Read the existing file first to confirm signature shape; if it constructs the title/body itself today, replace that with pass-through.

- [ ] **Step 8: Update existing tests to pass the new fields**

In every test that constructs `_ImplSessionOutput(...)` or calls `FakePrOpener` / `pr_opener.open(...)`, add the new fields. Specifically:

- `tests/services/smith_impl/test_impl_session.py`: every `_ImplSessionOutput(summary=..., files_edited=...)` becomes `_ImplSessionOutput(summary=..., files_edited=..., pr_title="[APP-X] test", pr_body="body")`.
- `tests/services/smith_impl/test_impl_gate.py`: same; also `gate_impl` now returns the output — adjust the assertions accordingly (the existing tests use `await gate_impl(...)` without binding; they'll still work, but the test that asserts on `pr_title` flow goes in T1 below).
- `tests/services/smith_impl/test_run.py`: the happy-path test's impl-session script entry `_ImplSessionOutput(summary="done", files_edited=["src/foo.py"])` becomes `_ImplSessionOutput(summary="done", files_edited=["src/foo.py"], pr_title="[APP-42] done", pr_body="# Summary\n\nbody")`.
- `tests/services/smith_impl/test_pr_opener.py` (if it exists): pass `title=""`, `body=""` (or sensible canned values).

- [ ] **Step 9: Add a test asserting pr_title/pr_body flow from impl session into pr_opener**

In `tests/services/smith_impl/test_run.py`, add this test (append to the existing `TestSmithImplRun` class):

```python
    @pytest.mark.asyncio
    async def test_pr_title_and_body_flow_from_impl_session_into_pr_opener(
        self, tmp_path: Path,
    ) -> None:
        spec_path = tmp_path / "repo" / "docs/spec.md"
        plan_path = tmp_path / "repo" / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _BriefDraft(body="brief")),
            ("APP-42", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("APP-42", _PlanSessionOutput(artifact_path=str(plan_path))),
            ("APP-42", _ImplSessionOutput(
                summary="done",
                files_edited=["src/foo.py"],
                pr_title="[APP-42] dark mode toggle",
                pr_body="## What changed\n- toggle\n## How it was tested\n- ./qc.sh",
            )),
        ])
        opener = FakePrOpener()
        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=llm,
            anderson_factory=FakeAndersonFactory(),
            claimer=FakeJiraClaimer(),
            pr_opener=opener,
            baseliner=FakeWorktreeBaseliner(),
        )
        assert result.result == "success"
        # The FakePrOpener doesn't store invocations today; we'll widen it
        # below to record the title/body it was called with.
```

Then widen `FakePrOpener` in `src/smith_acp/services/smith_impl/pr_opener.py` to record calls:

```python
class FakePrOpener:
    """Test double. Defaults to a canned GitHub URL."""

    _DEFAULT_URL = "https://github.com/myorg/repo/pull/1"

    def __init__(self) -> None:
        self._next_url: str | None = None
        self._next_failure: str | None = None
        self.calls: list[dict[str, str]] = []   # NEW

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
        title: str,
        body: str,
    ) -> PrOpenOutcome:
        del worktree, spec_path, plan_path
        self.calls.append({
            "ticket_key": ticket_key,
            "branch": branch,
            "title": title,
            "body": body,
        })
        if self._next_failure is not None:
            msg = self._next_failure
            self._next_failure = None
            return PrOpenOutcome(success=False, error_message=msg)
        url = self._next_url or self._DEFAULT_URL
        self._next_url = None
        return PrOpenOutcome(success=True, pr_url=url)
```

Then complete the test by asserting on `opener.calls`:

```python
        assert len(opener.calls) == 1
        assert opener.calls[0]["title"] == "[APP-42] dark mode toggle"
        assert "## What changed" in opener.calls[0]["body"]
```

- [ ] **Step 10: Run T1 tests + full suite**

```bash
uv run pytest tests/services/smith_impl/ -q
uv run pytest -q
uv run pyright src/ tests/ 2>&1 | tail -3
uv run ruff check src/ tests/
```

Expected: all green. If `_BriefDraft` / `_SpecSessionOutput` / `_PlanSessionOutput` imports are missing in test files, add them — they're already used elsewhere.

- [ ] **Step 11: Commit**

```bash
git add src/smith_acp/services/smith_impl/impl_session.py \
        src/smith_acp/services/smith_impl/impl_gate.py \
        src/smith_acp/services/smith_impl/run.py \
        src/smith_acp/services/smith_impl/prompts.py \
        src/smith_acp/services/smith_impl/pr_opener.py \
        src/smith_acp/services/smith_impl/open_pr.py \
        tests/services/smith_impl/
git commit -m "Phase 8c P8c-T1: agent-authored pr_title + pr_body plumbing

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: `shared/acli.py` utility

**Files:**
- Create: `src/smith_acp/shared/acli.py`
- Create: `tests/shared/test_acli.py`

- [ ] **Step 1: Write `acli.py`**

```python
"""acli — small async wrapper for the Atlassian CLI.

Two helpers used by AcliJiraClaimer and AcliJiraCandidateFetcher:
  _run_acli(*args) -> (returncode, stdout, stderr)
  _read_labels(ticket_key) -> list of label strings
"""
from __future__ import annotations

import asyncio
import json

_ACLI_BINARY = "acli"


async def _run_acli(*args: str) -> tuple[int, str, str]:
    """Run `acli <args>` and return (returncode, stdout, stderr)."""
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
    """Return the current labels list for a ticket. Raises on acli failure."""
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
    return [str(label) for label in labels]
```

- [ ] **Step 2: Write tests**

`tests/shared/test_acli.py`:

```python
"""Tests for shared/acli helpers."""
from __future__ import annotations

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.shared.acli import _read_labels, _run_acli  # pyright: ignore[reportPrivateUsage]


class TestRunAcli:
    @pytest.mark.asyncio
    async def test_returns_tuple_of_returncode_stdout_stderr(
        self, fp: FakeProcess,
    ) -> None:
        fp.register(
            ["acli", "jira", "workitem", "view", "--key", "APP-1"],
            stdout="ok",
            stderr="",
            returncode=0,
        )
        rc, stdout, stderr = await _run_acli(
            "jira", "workitem", "view", "--key", "APP-1",
        )
        assert rc == 0
        assert stdout == "ok"
        assert stderr == ""

    @pytest.mark.asyncio
    async def test_non_zero_returncode_propagates(self, fp: FakeProcess) -> None:
        fp.register(
            ["acli", "jira", "workitem", "view", "--key", "X"],
            stdout="",
            stderr="not found",
            returncode=2,
        )
        rc, _, stderr = await _run_acli("jira", "workitem", "view", "--key", "X")
        assert rc == 2
        assert "not found" in stderr


class TestReadLabels:
    @pytest.mark.asyncio
    async def test_returns_labels_list(self, fp: FakeProcess) -> None:
        fp.register(
            [
                "acli", "jira", "workitem", "view",
                "--key", "APP-1", "--fields", "labels", "--json",
            ],
            stdout='{"fields": {"labels": ["bug", "frontend"]}}',
            returncode=0,
        )
        labels = await _read_labels("APP-1")
        assert labels == ["bug", "frontend"]

    @pytest.mark.asyncio
    async def test_empty_labels_returns_empty_list(self, fp: FakeProcess) -> None:
        fp.register(
            [
                "acli", "jira", "workitem", "view",
                "--key", "APP-1", "--fields", "labels", "--json",
            ],
            stdout='{"fields": {"labels": []}}',
            returncode=0,
        )
        labels = await _read_labels("APP-1")
        assert labels == []

    @pytest.mark.asyncio
    async def test_missing_labels_field_returns_empty_list(
        self, fp: FakeProcess,
    ) -> None:
        fp.register(
            [
                "acli", "jira", "workitem", "view",
                "--key", "APP-1", "--fields", "labels", "--json",
            ],
            stdout='{"fields": {}}',
            returncode=0,
        )
        labels = await _read_labels("APP-1")
        assert labels == []

    @pytest.mark.asyncio
    async def test_acli_failure_raises_runtime_error(
        self, fp: FakeProcess,
    ) -> None:
        fp.register(
            [
                "acli", "jira", "workitem", "view",
                "--key", "BAD", "--fields", "labels", "--json",
            ],
            stdout="",
            stderr="not found",
            returncode=2,
        )
        with pytest.raises(RuntimeError, match="acli view failed"):
            await _read_labels("BAD")
```

- [ ] **Step 3: Run + commit**

```bash
uv run pytest tests/shared/test_acli.py -q
git add src/smith_acp/shared/acli.py tests/shared/test_acli.py
git commit -m "Phase 8c P8c-T2: shared/acli.py async wrapper

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: `SubprocessPrOpener`

**Files:**
- Modify: `src/smith_acp/services/smith_impl/pr_opener.py`
- Create: `tests/services/smith_impl/test_subprocess_pr_opener.py`

- [ ] **Step 1: Append `SubprocessPrOpener` to `pr_opener.py`**

Add this class at the bottom of the file (after `FakePrOpener`):

```python
import asyncio


class SubprocessPrOpener:
    """Production PrOpener — shells out to `gh pr create --draft`.

    The --draft flag is HARDCODED and intentional: Smith's PRs must
    always be drafts for human review. There is no override.
    See feedback_smith_acp_always_draft_pr memory.
    """

    async def open(
        self,
        *,
        ticket_key: str,
        branch: str,
        worktree: Path,
        spec_path: Path,
        plan_path: Path,
        title: str,
        body: str,
    ) -> PrOpenOutcome:
        del ticket_key, branch, spec_path, plan_path  # baked into title/body by the agent
        proc = await asyncio.create_subprocess_exec(
            "gh", "pr", "create",
            "--draft",
            "--base", "main",
            "--title", title,
            "--body", body,
            "--label", "smith-authored",
            cwd=str(worktree),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_bytes, stderr_bytes = await proc.communicate()
        stdout = stdout_bytes.decode("utf-8", errors="replace").strip()
        stderr = stderr_bytes.decode("utf-8", errors="replace").strip()
        if proc.returncode != 0:
            return PrOpenOutcome(
                success=False,
                error_message=(stderr or stdout)[:500],
            )
        return PrOpenOutcome(success=True, pr_url=stdout)
```

- [ ] **Step 2: Write `test_subprocess_pr_opener.py`**

```python
"""Tests for SubprocessPrOpener."""
from __future__ import annotations

from pathlib import Path

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_impl.pr_opener import SubprocessPrOpener


class TestSubprocessPrOpener:
    @pytest.mark.asyncio
    async def test_success_returns_pr_url_from_stdout(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        fp.register(
            [
                "gh", "pr", "create",
                "--draft",
                "--base", "main",
                "--title", "[APP-1] x",
                "--body", "body",
                "--label", "smith-authored",
            ],
            stdout="https://github.com/x/y/pull/1\n",
            returncode=0,
        )
        result = await SubprocessPrOpener().open(
            ticket_key="APP-1",
            branch="task/x",
            worktree=tmp_path,
            spec_path=tmp_path / "spec.md",
            plan_path=tmp_path / "plan.md",
            title="[APP-1] x",
            body="body",
        )
        assert result.success
        assert result.pr_url == "https://github.com/x/y/pull/1"

    @pytest.mark.asyncio
    async def test_failure_returns_stderr(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        fp.register(
            [
                "gh", "pr", "create",
                "--draft",
                "--base", "main",
                "--title", "[APP-1] x",
                "--body", "body",
                "--label", "smith-authored",
            ],
            stderr="GraphQL: A pull request already exists\n",
            returncode=1,
        )
        result = await SubprocessPrOpener().open(
            ticket_key="APP-1",
            branch="task/x",
            worktree=tmp_path,
            spec_path=tmp_path / "spec.md",
            plan_path=tmp_path / "plan.md",
            title="[APP-1] x",
            body="body",
        )
        assert not result.success
        assert "already exists" in (result.error_message or "")

    @pytest.mark.asyncio
    async def test_draft_flag_is_present(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        """Smith's PRs must always be drafts. This test pins that invariant."""
        fp.register(
            [
                "gh", "pr", "create",
                "--draft",
                "--base", "main",
                "--title", "t",
                "--body", "b",
                "--label", "smith-authored",
            ],
            stdout="https://x/pull/1\n",
            returncode=0,
        )
        await SubprocessPrOpener().open(
            ticket_key="APP-1",
            branch="task/x",
            worktree=tmp_path,
            spec_path=tmp_path / "spec.md",
            plan_path=tmp_path / "plan.md",
            title="t",
            body="b",
        )
        calls = list(fp.calls)
        assert len(calls) == 1
        argv = calls[0]
        assert "--draft" in argv
```

- [ ] **Step 3: Run + commit**

```bash
uv run pytest tests/services/smith_impl/test_subprocess_pr_opener.py -q
git add src/smith_acp/services/smith_impl/pr_opener.py tests/services/smith_impl/test_subprocess_pr_opener.py
git commit -m "Phase 8c P8c-T3: SubprocessPrOpener (gh pr create --draft, always)

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: `SubprocessWorktreeBaseliner`

**Files:**
- Modify: `src/smith_acp/services/smith_impl/worktree_baseliner.py`
- Create: `tests/services/smith_impl/test_subprocess_worktree_baseliner.py`

- [ ] **Step 1: Append `SubprocessWorktreeBaseliner`**

```python
import asyncio


class SubprocessWorktreeBaseliner:
    """Production WorktreeBaseliner — runs `git merge-base origin/main HEAD`.

    Returns a git_range of the form `<baseline>...HEAD`. Raises RuntimeError
    on subprocess failure or empty output — these are operator-setup errors
    (missing origin/main, detached HEAD), not stuck-gate conditions.
    """

    async def derive_git_range(self, *, worktree: Path) -> str:
        proc = await asyncio.create_subprocess_exec(
            "git", "merge-base", "origin/main", "HEAD",
            cwd=str(worktree),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_bytes, stderr_bytes = await proc.communicate()
        stdout = stdout_bytes.decode("utf-8", errors="replace").strip()
        stderr = stderr_bytes.decode("utf-8", errors="replace").strip()
        if proc.returncode != 0:
            raise RuntimeError(
                f"git merge-base failed (exit {proc.returncode}): {stderr[:500]}"
            )
        if not stdout:
            raise RuntimeError("git merge-base returned empty output")
        return f"{stdout}...HEAD"
```

- [ ] **Step 2: Tests**

`tests/services/smith_impl/test_subprocess_worktree_baseliner.py`:

```python
"""Tests for SubprocessWorktreeBaseliner."""
from __future__ import annotations

from pathlib import Path

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_impl.worktree_baseliner import (
    SubprocessWorktreeBaseliner,
)


class TestSubprocessWorktreeBaseliner:
    @pytest.mark.asyncio
    async def test_returns_baseline_to_head_range(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        fp.register(
            ["git", "merge-base", "origin/main", "HEAD"],
            stdout="abc123def\n",
            returncode=0,
        )
        result = await SubprocessWorktreeBaseliner().derive_git_range(
            worktree=tmp_path,
        )
        assert result == "abc123def...HEAD"

    @pytest.mark.asyncio
    async def test_non_zero_exit_raises_runtime_error(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        fp.register(
            ["git", "merge-base", "origin/main", "HEAD"],
            stderr="fatal: Not a valid object name origin/main\n",
            returncode=128,
        )
        with pytest.raises(RuntimeError, match="git merge-base failed"):
            await SubprocessWorktreeBaseliner().derive_git_range(
                worktree=tmp_path,
            )

    @pytest.mark.asyncio
    async def test_empty_output_raises_runtime_error(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        fp.register(
            ["git", "merge-base", "origin/main", "HEAD"],
            stdout="\n",
            returncode=0,
        )
        with pytest.raises(RuntimeError, match="empty output"):
            await SubprocessWorktreeBaseliner().derive_git_range(
                worktree=tmp_path,
            )
```

- [ ] **Step 3: Run + commit**

```bash
uv run pytest tests/services/smith_impl/test_subprocess_worktree_baseliner.py -q
git add src/smith_acp/services/smith_impl/worktree_baseliner.py tests/services/smith_impl/test_subprocess_worktree_baseliner.py
git commit -m "Phase 8c P8c-T4: SubprocessWorktreeBaseliner (git merge-base)

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 5: `AcliJiraClaimer`

**Files:**
- Modify: `src/smith_acp/services/smith_impl/jira_claimer.py`
- Create: `tests/services/smith_impl/test_acli_jira_claimer.py`

- [ ] **Step 1: Append `AcliJiraClaimer`**

```python
from smith_acp.shared.acli import _read_labels, _run_acli


class AcliJiraClaimer:
    """Production JiraClaimer — shells out to `acli jira workitem`.

    Three steps per claim:
      1. Read current labels (acli view)
      2. Transition to target_status (acli transition)
      3. Append smith_label to labels via read-modify-write
         (acli edit --labels CSV; idempotent — skip step 3 if label
         already present in step 1's read)
    """

    def __init__(
        self,
        *,
        target_status: str,
        smith_label: str = "smith-implementing",
    ) -> None:
        self._target_status = target_status
        self._smith_label = smith_label

    async def claim(self, *, ticket_key: str) -> ClaimOutcome:
        try:
            current_labels = await _read_labels(ticket_key)
        except RuntimeError as e:
            return ClaimOutcome(
                success=False,
                error_message=f"label read failed: {e}",
            )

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

- [ ] **Step 2: Tests**

`tests/services/smith_impl/test_acli_jira_claimer.py`:

```python
"""Tests for AcliJiraClaimer."""
from __future__ import annotations

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_impl.jira_claimer import AcliJiraClaimer


def _claimer() -> AcliJiraClaimer:
    return AcliJiraClaimer(target_status="In Progress")


class TestAcliJiraClaimer:
    @pytest.mark.asyncio
    async def test_happy_path_runs_three_acli_commands(
        self, fp: FakeProcess,
    ) -> None:
        fp.register(
            ["acli", "jira", "workitem", "view", "--key", "APP-1",
             "--fields", "labels", "--json"],
            stdout='{"fields": {"labels": ["frontend"]}}',
            returncode=0,
        )
        fp.register(
            ["acli", "jira", "workitem", "transition",
             "--key", "APP-1", "--status", "In Progress", "--yes"],
            returncode=0,
        )
        fp.register(
            ["acli", "jira", "workitem", "edit",
             "--key", "APP-1", "--labels", "frontend,smith-implementing", "--yes"],
            returncode=0,
        )
        result = await _claimer().claim(ticket_key="APP-1")
        assert result.success
        assert len(fp.calls) == 3

    @pytest.mark.asyncio
    async def test_label_already_present_skips_edit(
        self, fp: FakeProcess,
    ) -> None:
        fp.register(
            ["acli", "jira", "workitem", "view", "--key", "APP-1",
             "--fields", "labels", "--json"],
            stdout='{"fields": {"labels": ["smith-implementing"]}}',
            returncode=0,
        )
        fp.register(
            ["acli", "jira", "workitem", "transition",
             "--key", "APP-1", "--status", "In Progress", "--yes"],
            returncode=0,
        )
        result = await _claimer().claim(ticket_key="APP-1")
        assert result.success
        assert len(fp.calls) == 2

    @pytest.mark.asyncio
    async def test_transition_failure_returns_outcome(
        self, fp: FakeProcess,
    ) -> None:
        fp.register(
            ["acli", "jira", "workitem", "view", "--key", "APP-1",
             "--fields", "labels", "--json"],
            stdout='{"fields": {"labels": []}}',
            returncode=0,
        )
        fp.register(
            ["acli", "jira", "workitem", "transition",
             "--key", "APP-1", "--status", "In Progress", "--yes"],
            stderr="No transition available",
            returncode=2,
        )
        result = await _claimer().claim(ticket_key="APP-1")
        assert not result.success
        assert "transition failed" in (result.error_message or "")

    @pytest.mark.asyncio
    async def test_label_read_failure_short_circuits(
        self, fp: FakeProcess,
    ) -> None:
        fp.register(
            ["acli", "jira", "workitem", "view", "--key", "BAD",
             "--fields", "labels", "--json"],
            stderr="Issue does not exist",
            returncode=2,
        )
        result = await _claimer().claim(ticket_key="BAD")
        assert not result.success
        assert "label read failed" in (result.error_message or "")
        # No transition was attempted
        assert len(fp.calls) == 1

    @pytest.mark.asyncio
    async def test_empty_labels_list_doesnt_break_csv(
        self, fp: FakeProcess,
    ) -> None:
        fp.register(
            ["acli", "jira", "workitem", "view", "--key", "APP-1",
             "--fields", "labels", "--json"],
            stdout='{"fields": {"labels": []}}',
            returncode=0,
        )
        fp.register(
            ["acli", "jira", "workitem", "transition",
             "--key", "APP-1", "--status", "In Progress", "--yes"],
            returncode=0,
        )
        fp.register(
            ["acli", "jira", "workitem", "edit",
             "--key", "APP-1", "--labels", "smith-implementing", "--yes"],
            returncode=0,
        )
        result = await _claimer().claim(ticket_key="APP-1")
        assert result.success
```

- [ ] **Step 3: Run + commit**

```bash
uv run pytest tests/services/smith_impl/test_acli_jira_claimer.py -q
git add src/smith_acp/services/smith_impl/jira_claimer.py tests/services/smith_impl/test_acli_jira_claimer.py
git commit -m "Phase 8c P8c-T5: AcliJiraClaimer (transition + read-modify-write label add)

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 6: `AcliJiraCandidateFetcher` + `jira_max_story_points` config

**Files:**
- Modify: `src/smith_acp/watchdog/pollers/jira_candidate_fetcher.py`
- Modify: `src/smith_acp/state/watchdog_config.py`
- Create: `tests/watchdog/pollers/test_acli_jira_candidate_fetcher.py`
- Modify: `tests/state/test_watchdog_config.py` (if it exists)

- [ ] **Step 1: Add `jira_max_story_points` to `WatchdogConfig`**

In `src/smith_acp/state/watchdog_config.py`, append to the class:

```python
    jira_max_story_points: int = Field(default=2, ge=1, le=13)
```

If a `test_watchdog_config.py` exists with construction examples, no change needed — the field has a default.

- [ ] **Step 2: Append `AcliJiraCandidateFetcher`**

In `src/smith_acp/watchdog/pollers/jira_candidate_fetcher.py`:

```python
import json

from smith_acp.shared.acli import _run_acli


class AcliJiraCandidateFetcher:
    """Production JiraCandidateFetcher — JQL search via `acli`.

    JQL convention (matches the previous smith-agent repo):

        assignee = currentUser()
          AND status = "<eligible_status>"
          AND sprint in openSprints()
          AND "Story Points" <= <max_story_points>
          AND labels not in (auto-impl-failed, smith-implementing, no-auto-impl)
          AND project = <project_key>
        ORDER BY priority DESC, created ASC
    """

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
    ) -> None:
        self._project_key = project_key
        self._eligible_status = eligible_status
        self._max_story_points = max_story_points
        self._excluded_labels = excluded_labels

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
        return [str(item["key"]) for item in items]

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

- [ ] **Step 3: Tests**

Create `tests/watchdog/pollers/test_acli_jira_candidate_fetcher.py`:

```python
"""Tests for AcliJiraCandidateFetcher."""
from __future__ import annotations

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.watchdog.pollers.jira_candidate_fetcher import (
    AcliJiraCandidateFetcher,
)


def _fetcher() -> AcliJiraCandidateFetcher:
    return AcliJiraCandidateFetcher(
        project_key="APP",
        eligible_status="Ready for Development",
        max_story_points=2,
    )


class TestAcliJiraCandidateFetcher:
    @pytest.mark.asyncio
    async def test_returns_keys_from_search_payload(
        self, fp: FakeProcess,
    ) -> None:
        fp.register(
            ["acli", "jira", "workitem", "search",
             fp.any(min=1, max=1),                # the --jql arg slot
             "--fields", "summary,priority", "--json"],
            stdout='[{"key": "APP-1"}, {"key": "APP-2"}]',
            returncode=0,
        )
        # the --jql line is dynamic; reconstruct the actual command shape:
        # we'll use a more permissive registration via `occurrences=1` and a
        # callable matcher below instead.

    @pytest.mark.asyncio
    async def test_returns_keys_with_explicit_jql_match(
        self, fp: FakeProcess,
    ) -> None:
        # Build the expected JQL deterministically.
        expected_jql = (
            'assignee = currentUser() '
            'AND status = "Ready for Development" '
            'AND sprint in openSprints() '
            'AND "Story Points" <= 2 '
            'AND labels not in (auto-impl-failed, smith-implementing, no-auto-impl) '
            'AND project = APP '
            'ORDER BY priority DESC, created ASC'
        )
        fp.register(
            ["acli", "jira", "workitem", "search",
             "--jql", expected_jql,
             "--fields", "summary,priority", "--json"],
            stdout='[{"key": "APP-1"}, {"key": "APP-2"}]',
            returncode=0,
        )
        result = await _fetcher().fetch()
        assert result == ["APP-1", "APP-2"]

    @pytest.mark.asyncio
    async def test_empty_results(self, fp: FakeProcess) -> None:
        expected_jql = (
            'assignee = currentUser() '
            'AND status = "Ready for Development" '
            'AND sprint in openSprints() '
            'AND "Story Points" <= 2 '
            'AND labels not in (auto-impl-failed, smith-implementing, no-auto-impl) '
            'AND project = APP '
            'ORDER BY priority DESC, created ASC'
        )
        fp.register(
            ["acli", "jira", "workitem", "search",
             "--jql", expected_jql,
             "--fields", "summary,priority", "--json"],
            stdout='[]',
            returncode=0,
        )
        result = await _fetcher().fetch()
        assert result == []

    @pytest.mark.asyncio
    async def test_non_zero_exit_raises(self, fp: FakeProcess) -> None:
        expected_jql = (
            'assignee = currentUser() '
            'AND status = "Ready for Development" '
            'AND sprint in openSprints() '
            'AND "Story Points" <= 2 '
            'AND labels not in (auto-impl-failed, smith-implementing, no-auto-impl) '
            'AND project = APP '
            'ORDER BY priority DESC, created ASC'
        )
        fp.register(
            ["acli", "jira", "workitem", "search",
             "--jql", expected_jql,
             "--fields", "summary,priority", "--json"],
            stderr="Bad JQL",
            returncode=2,
        )
        with pytest.raises(RuntimeError, match="acli search failed"):
            await _fetcher().fetch()

    @pytest.mark.asyncio
    async def test_max_story_points_flows_into_jql(
        self, fp: FakeProcess,
    ) -> None:
        fetcher = AcliJiraCandidateFetcher(
            project_key="APP",
            eligible_status="Ready for Development",
            max_story_points=5,
        )
        expected_jql = (
            'assignee = currentUser() '
            'AND status = "Ready for Development" '
            'AND sprint in openSprints() '
            'AND "Story Points" <= 5 '
            'AND labels not in (auto-impl-failed, smith-implementing, no-auto-impl) '
            'AND project = APP '
            'ORDER BY priority DESC, created ASC'
        )
        fp.register(
            ["acli", "jira", "workitem", "search",
             "--jql", expected_jql,
             "--fields", "summary,priority", "--json"],
            stdout='[]',
            returncode=0,
        )
        await fetcher.fetch()
        # Test passes if fp.register matched — otherwise pytest-subprocess raises.
```

Delete the stub `test_returns_keys_from_search_payload` test (the first method above) — it doesn't have a real assertion and was a draft. Only the `_with_explicit_jql_match` variants exercise real behaviour.

- [ ] **Step 4: Run + commit**

```bash
uv run pytest tests/watchdog/pollers/test_acli_jira_candidate_fetcher.py -q
uv run pytest -q   # full suite
uv run pyright src/ tests/ 2>&1 | tail -3
uv run ruff check src/ tests/
git add src/smith_acp/watchdog/pollers/jira_candidate_fetcher.py \
        src/smith_acp/state/watchdog_config.py \
        tests/watchdog/pollers/test_acli_jira_candidate_fetcher.py
git commit -m "Phase 8c P8c-T6: AcliJiraCandidateFetcher + jira_max_story_points

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

### Task 7: Phase-level review

- [ ] **Step 1: Verify baseline is clean**

```bash
uv run pytest -q
uv run pyright src/ tests/ 2>&1 | tail -3
uv run ruff check src/ tests/
grep -rn "FakeFixApplier\|invoke_skill\|SkillRunner\|ReviseArtifactFn" src/ tests/
```

All green; grep returns zero.

- [ ] **Step 2: Dispatch the phase-level review subagent**

Use `feature-dev:code-reviewer`. Prompt:

> Conduct a phase-level review of Phase 8c (smith-impl production wiring) at `/Users/lukas.rieger/StudioProjects/smith-agent-acp`.
>
> Phase 8c commits are everything `git log --oneline | grep "Phase 8c"` lists. Spec: `docs/superpowers/specs/2026-05-13-phase-8c-smith-impl-production-wiring-design.md`. Plan: `docs/superpowers/plans/2026-05-13-phase-8c-smith-impl-production-wiring.md`. Read the spec FIRST.
>
> Verify:
> 1. `SubprocessPrOpener` hardcodes `--draft` — the test pinning this invariant exists and would actually fail if `--draft` were removed.
> 2. Agent-authored PR content: `_ImplSessionOutput` has `pr_title` + `pr_body` as REQUIRED fields; `gate_impl` returns `_ImplSessionOutput`; `smith_impl_run` threads them into `pr_opener.open(...)`.
> 3. `AcliJiraClaimer`'s read-modify-write label flow is idempotent: if the label is already in the read result, the edit command must be skipped (test exists; verify it actually asserts on `len(fp.calls)`).
> 4. `AcliJiraCandidateFetcher`'s JQL composition matches the spec's exact string for the default config.
> 5. `SubprocessWorktreeBaseliner` raises `RuntimeError` (not returns an outcome) on subprocess failure, per the spec.
> 6. `shared/acli.py` is the SOLE place that knows about the `acli` binary name; no duplicate `_ACLI_BINARY` constants.
> 7. Test isolation: every new test uses `pytest-subprocess` `fp` fixture. No real `gh`/`acli`/`git` invocations. Phase 8a's argv-denylist is the backstop.
> 8. Pyright clean (0 errors). Ruff clean.
> 9. The spec's "What's preserved" list: every preserved interface still exists with its old signature, except where the spec explicitly widened it (`PrOpener.open()` gains `title`/`body`).
> 10. Pydantic models that gained required fields update ALL their construction sites; no orphaned tests construct old-shape models.
>
> Report findings high/medium/low. Cap under ~600 words. Empty findings is valid.

- [ ] **Step 3: Apply review fixes**

If the review surfaces real issues (not mis-reads of the spec, not theoretical edge cases), fix inline. Add tests. Commit as `Phase 8c P8c-T7: review fixes (...)`.

- [ ] **Step 4: Update memory**

Create `project_smith_acp_phase_8c_state.md` and link from `MEMORY.md`. Note that the daemon can now run end-to-end with real impls; identify any next-phase work (likely Phase 9 for the daemon-side stuck-handling and `auto-impl-failed` label management).

---

## Self-review

**Spec coverage.** Mapping each spec section to a task:
- "SubprocessPrOpener" → T3 ✓
- "SubprocessWorktreeBaseliner" → T4 ✓
- "AcliJiraClaimer" → T5 ✓
- "AcliJiraCandidateFetcher + jira_max_story_points" → T6 ✓
- "Plumbing change: agent-authored PR content" → T1 ✓
- "shared/acli.py helper" → T2 ✓
- "PR system prompt addition" → T1 Step 3 ✓
- "ALWAYS-DRAFT invariant + pinning test" → T3 Step 2 (the `test_draft_flag_is_present` test) ✓
- "Phase-level review" → T7 ✓

**Placeholder scan.** No TBDs. Every step has the actual code or command. One test stub (`test_returns_keys_from_search_payload` in T6) is explicitly flagged to delete — replaced by the `_with_explicit_jql_match` variants.

**Type consistency.** `pr_title: str` and `pr_body: str` are required fields in T1; same names everywhere they appear (impl_session, prompts, gate_impl, smith_impl_run, pr_opener Protocol + Fake + Subprocess, tests). `title: str, body: str` are the kwargs at the pr_opener.open() level (different names from the model field — `pr_*` prefix is on the model only because the model carries other non-PR fields like `summary`/`files_edited`). This is intentional: the model groups all output, the function kwargs name the PR specifically.

**Potential rough edge — `_BriefDraft`/`_SpecSessionOutput`/`_PlanSessionOutput` imports in T1 Step 9 test.** These already exist in `tests/services/smith_impl/test_run.py` (Phase 5.5 added them). The new test reuses the same imports; no new imports needed.

**Potential rough edge — open_pr.py.** T1 Step 7 modifies open_pr.py without showing me the current shape. Engineer reads the file first, confirms it just delegates to `opener.open(...)`, and adds the new kwargs. If open_pr currently constructs the title itself (string formatting), that construction is removed and replaced with pass-through.

**Potential rough edge — pyright on `dict[str, str]` for FakePrOpener.calls.** Pyright may want `dict[str, str]` constructed explicitly. If `calls.append({...})` complains, switch to a small frozen pydantic model `_FakePrOpenerCall(BaseModel)` and append instances. Defer to the engineer's judgment on first run.

**Potential rough edge — pytest-subprocess `fp.calls` vs. registered command shape.** When `--jql` arg is long and contains spaces, pytest-subprocess matches the FULL argv list (not a single concatenated string). The tests use full-list registration with the exact JQL string — verified against existing Phase 8b test patterns.
