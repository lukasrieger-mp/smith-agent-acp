# Phase 5.5 — smith-impl Holistic Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Apply the Phase 4.5 holistic-session pattern to smith-impl: each gate (`gate_spec`, `gate_plan`, `gate_impl`) and `enrich_brief` becomes one `LlmClient.run_agentic_session` call. Remove the `SkillRunner` per-step abstraction and the `ReviseArtifactFn` per-round revision callback.

**Architecture:** Per-round agentic session per gate, code drives the round-cap loop. The session takes `prior_findings` and `prior_artifact_path` as parameters, reads the existing artifact via its own tools, and writes/revises in place. Round-cap (3), convergence rule ("no high-severity findings"), and `ImplementTicketOutcome` shape stay in code.

**Tech Stack:** Python 3.13, pydantic, claude-agent-sdk, pytest-asyncio, pytest-socket + pytest-subprocess (Phase 8a guardrails).

**Spec:** `docs/superpowers/specs/2026-05-13-phase-5_5-smith-impl-holistic-design.md`

---

## File structure summary

**Create:**
- `src/smith_acp/services/smith_impl/prompts.py` — shared system prompts + findings-rendering helper
- `src/smith_acp/services/smith_impl/spec_session.py`
- `src/smith_acp/services/smith_impl/plan_session.py`
- `src/smith_acp/services/smith_impl/impl_session.py`
- `tests/services/smith_impl/test_prompts.py`
- `tests/services/smith_impl/test_spec_session.py`
- `tests/services/smith_impl/test_plan_session.py`
- `tests/services/smith_impl/test_impl_session.py`

**Modify:**
- `src/smith_acp/services/smith_impl/enrich.py` (T1)
- `src/smith_acp/services/smith_impl/anderson_loop.py` (T6)
- `src/smith_acp/services/smith_impl/spec_gate.py` (T7)
- `src/smith_acp/services/smith_impl/plan_gate.py` (T8)
- `src/smith_acp/services/smith_impl/impl_gate.py` (T9)
- `src/smith_acp/services/smith_impl/run.py` (T10)
- corresponding test files

**Delete (T11):**
- `src/smith_acp/shared/skill_runner.py`
- `src/smith_acp/services/smith_impl/revise_artifact.py`
- `tests/shared/test_skill_runner.py`
- `tests/services/smith_impl/test_revise_artifact.py`

---

## Tasks

### Task 1: `enrich_brief` switches to `run_agentic_session`

**Files:**
- Modify: `src/smith_acp/services/smith_impl/enrich.py`
- Modify: `tests/services/smith_impl/test_enrich.py`

- [ ] **Step 1: Rewrite `enrich.py`** to use `run_agentic_session`.

Replace the file with:

```python
"""enrich_brief — write a brief.md file for the ticket via one agentic session.

The agent has full tool access: it can read JIRA via available tools, grep the
target repo, reference CLAUDE.md, and read past tickets/PRs/specs. Output is
still a minimal markdown body (extensible later).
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
    "non-obvious context. Output markdown.\n\n"
    "You have FULL Claude Code tool access and every installed plugin/skill. "
    "STRONGLY RECOMMENDED: use Read/Grep/Glob to examine the target repository "
    "(especially CLAUDE.md and recent PRs/specs) for context before drafting. "
    "You may use any other tool or skill that helps.\n\n"
    "When done, emit a single JSON `_BriefDraft` object whose `body` field is "
    "the markdown brief. The JSON is the LAST thing you write — no prose after it."
)


async def enrich_brief(
    *, ticket_key: str, brief_dir: Path, target_repo: Path, llm: LlmClient,
) -> Path:
    """Produce a brief.md file in brief_dir; return its path."""
    user_prompt = (
        f"Ticket {ticket_key} — write the brief (one paragraph in markdown). "
        f"Examine the target repository at {target_repo} for context."
    )
    draft = await llm.run_agentic_session(
        system=_BRIEF_SYSTEM_PROMPT,
        user=user_prompt,
        cwd=target_repo,
        output_type=_BriefDraft,
    )
    brief_path = brief_dir / "brief.md"
    brief_path.write_text(draft.body)
    return brief_path
```

Note the new `target_repo: Path` parameter — the agent needs to know where to look.

- [ ] **Step 2: Rewrite `tests/services/smith_impl/test_enrich.py`** to script the agentic session.

Replace the file with:

```python
"""Tests for enrich_brief — agentic-session brief production."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.services.smith_impl.enrich import _BriefDraft, enrich_brief  # pyright: ignore[reportPrivateUsage]
from smith_acp.shared import FakeLlmClient


class TestEnrichBrief:
    @pytest.mark.asyncio
    async def test_writes_brief_md_with_session_body(self, tmp_path: Path) -> None:
        target_repo = tmp_path / "repo"
        target_repo.mkdir()
        brief_dir = tmp_path / "wt"
        brief_dir.mkdir()
        llm = FakeLlmClient(agentic_session_script=[
            ("Ticket APP-42", _BriefDraft(body="# brief\n\nuser wants X")),
        ])
        brief_path = await enrich_brief(
            ticket_key="APP-42",
            brief_dir=brief_dir,
            target_repo=target_repo,
            llm=llm,
        )
        assert brief_path == brief_dir / "brief.md"
        assert brief_path.read_text() == "# brief\n\nuser wants X"

    @pytest.mark.asyncio
    async def test_uses_agentic_session_not_call(self, tmp_path: Path) -> None:
        target_repo = tmp_path / "repo"
        target_repo.mkdir()
        llm = FakeLlmClient(agentic_session_script=[
            ("Ticket APP-1", _BriefDraft(body="x")),
        ])
        await enrich_brief(
            ticket_key="APP-1",
            brief_dir=tmp_path,
            target_repo=target_repo,
            llm=llm,
        )
        assert len(llm.session_calls) == 1
        assert len(llm.calls) == 0

    @pytest.mark.asyncio
    async def test_passes_target_repo_as_cwd(self, tmp_path: Path) -> None:
        target_repo = tmp_path / "repo"
        target_repo.mkdir()
        llm = FakeLlmClient(agentic_session_script=[
            ("Ticket APP-1", _BriefDraft(body="x")),
        ])
        await enrich_brief(
            ticket_key="APP-1",
            brief_dir=tmp_path,
            target_repo=target_repo,
            llm=llm,
        )
        assert len(llm.session_calls) == 1
        assert str(target_repo) in llm.session_calls[0].user
```

- [ ] **Step 3: Update any caller** of `enrich_brief` to pass `target_repo`.

Run: `grep -rn "enrich_brief" src/ tests/ 2>&1`

The only production caller is `smith_impl_run` in `services/smith_impl/run.py` line 58. It currently passes `ticket_key`, `brief_dir`, `llm`. Update the call site:

```python
brief_path = await enrich_brief(
    ticket_key=input.ticket_key,
    brief_dir=input.worktree,
    target_repo=input.target_repo,
    llm=llm,
)
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/services/smith_impl/test_enrich.py tests/services/test_smith_impl_run.py -q` (or whichever test_run-equivalent exists)

Expected: PASS.

- [ ] **Step 5: Run the full suite + pyright + ruff**

Run: `uv run pytest -q && uv run pyright src/ tests/ 2>&1 | tail -3 && uv run ruff check src/ tests/`

Expected: all green. If `test_smith_impl_run.py` fails due to the new `target_repo` parameter, update its call to `enrich_brief` (or, if it uses `smith_impl_run`, pass the existing `target_repo` field).

- [ ] **Step 6: Commit**

```bash
git add src/smith_acp/services/smith_impl/enrich.py tests/services/smith_impl/test_enrich.py
git commit -m "Phase 5.5 P5.5-T1: enrich_brief uses run_agentic_session"
```

If `run.py` was also touched, include it in the same commit.

---

### Task 2: Shared prompts module

**Files:**
- Create: `src/smith_acp/services/smith_impl/prompts.py`
- Create: `tests/services/smith_impl/test_prompts.py`

This task creates the three gate system prompts AND a shared `render_prior_findings` helper used by all three session-prompt builders.

- [ ] **Step 1: Write `prompts.py`**

```python
"""System prompts + user-prompt helpers for smith-impl's three gate sessions.

Each gate (spec / plan / impl) has:
  - a constant system prompt (full tool/skill access; STRONGLY RECOMMENDED
    skills named per gate)
  - a user-prompt builder that folds in `prior_findings` on round >= 2

The `render_prior_findings` helper is shared — Anderson's findings render as
a markdown bullet list with file/line/description when present.
"""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import Finding


def render_prior_findings(
    findings: list[Finding] | None, round_num: int,
) -> str:
    """Render Anderson's prior-round findings as a markdown user-prompt section.

    Returns the empty string on round 1 (findings is None or empty).
    """
    if not findings:
        return ""
    high_sev = [f for f in findings if f.severity == "high"]
    if not high_sev:
        return ""
    lines = [
        "",
        f"## Anderson's findings from round {round_num - 1}",
        "",
        "Revise the artifact in place to address each finding below.",
        "",
    ]
    for f in high_sev:
        location = f.location or "(no file/line)"
        lines.append(f"- **{location}**: {f.description}")
    return "\n".join(lines)


SPEC_SYSTEM_PROMPT = """\
You are Smith, producing the implementation spec for a ticket.

Read the brief at the provided path. Read the repository's CLAUDE.md
hierarchy and relevant code. Write the spec as a markdown file under
`docs/superpowers/specs/`. Filename convention:
`<date>-<ticket_key>-<topic>-design.md`. You pick `<date>` (YYYY-MM-DD)
and `<topic>` (kebab-case slug from the ticket).

On round >= 2, the user prompt will name `prior_artifact_path` — read
that file and revise it in place; do NOT create a new file.

You have FULL Claude Code tool access and every installed plugin/skill.
STRONGLY RECOMMENDED: use `superpowers:brainstorming` for the spec
exploration. You may use any other tool or skill that helps.

When done, emit a single JSON `_SpecSessionOutput` whose `artifact_path`
field is the absolute path to the spec you wrote. The JSON is the
LAST thing you write — no prose or commentary after it.
"""


PLAN_SYSTEM_PROMPT = """\
You are Smith, producing the implementation plan from an approved spec.

Read the spec at the provided path. Write the plan as a markdown file
under `docs/superpowers/plans/`. Filename convention:
`<date>-<ticket_key>-<topic>.md`. You pick `<date>` and `<topic>`.

On round >= 2, the user prompt will name `prior_artifact_path` — read
that file and revise it in place; do NOT create a new file.

You have FULL Claude Code tool access and every installed plugin/skill.
STRONGLY RECOMMENDED: use `superpowers:writing-plans` for the planning
work. You may use any other tool or skill that helps.

When done, emit a single JSON `_PlanSessionOutput` whose `artifact_path`
field is the absolute path to the plan you wrote. The JSON is the
LAST thing you write — no prose or commentary after it.
"""


IMPL_SYSTEM_PROMPT_DEFAULT = """\
You are Smith, implementing an approved plan inside a clean worktree.

Read the plan at the provided path. Implement it. The worktree IS the
artifact — your edits land directly in the files.

You have FULL Claude Code tool access and every installed plugin/skill.
STRONGLY RECOMMENDED: use `superpowers:subagent-driven-development` to
execute the plan task-by-task with discipline. You may use any other
tool or skill that helps.

Quality gate: after your edits, run `./quality-check.sh` via Bash from
the worktree root. If it fails, fix the breakage and re-run. Iterate
until it passes. Only emit the final JSON once `./quality-check.sh`
exits 0. If the script is missing, skip this step.

On round >= 2, the user prompt will list Anderson's findings from the
prior round. Inspect the current worktree state (git diff against the
baseline), address each finding, re-run the quality gate, and emit a
fresh `_ImplSessionOutput`.

When done, emit a single JSON `_ImplSessionOutput` with a `summary`
and `files_edited` list. The JSON is the LAST thing you write.
"""


IMPL_SYSTEM_PROMPT_CONFIDENT = """\
You are Smith, implementing an approved plan inside a clean worktree.

Read the plan at the provided path. Implement it. The worktree IS the
artifact — your edits land directly in the files.

You have FULL Claude Code tool access and every installed plugin/skill.
STRONGLY RECOMMENDED: use `superpowers:subagent-driven-development` to
execute the plan task-by-task with discipline. You may use any other
tool or skill that helps.

The user has marked this ticket as CONFIDENT — trust your edits and
skip the `./quality-check.sh` loop. Emit the final JSON once edits
are complete.

On round >= 2, the user prompt will list Anderson's findings from the
prior round. Inspect the current worktree state (git diff against the
baseline), address each finding, and emit a fresh `_ImplSessionOutput`.

When done, emit a single JSON `_ImplSessionOutput` with a `summary`
and `files_edited` list. The JSON is the LAST thing you write.
"""


def build_spec_user_prompt(
    *,
    brief_path: Path,
    ticket_key: str,
    prior_artifact_path: Path | None,
    prior_findings: list[Finding] | None,
    round_num: int,
) -> str:
    """User prompt for run_spec_session."""
    lines = [
        f"Ticket: {ticket_key}",
        f"Brief: {brief_path}",
        f"Round: {round_num} of at most 3.",
    ]
    if prior_artifact_path is not None:
        lines.append(f"prior_artifact_path: {prior_artifact_path}")
    lines.append("")
    lines.append("Read the brief and produce the implementation spec.")
    lines.append(render_prior_findings(prior_findings, round_num))
    return "\n".join(lines).rstrip() + "\n"


def build_plan_user_prompt(
    *,
    spec_path: Path,
    ticket_key: str,
    prior_artifact_path: Path | None,
    prior_findings: list[Finding] | None,
    round_num: int,
) -> str:
    """User prompt for run_plan_session."""
    lines = [
        f"Ticket: {ticket_key}",
        f"Spec: {spec_path}",
        f"Round: {round_num} of at most 3.",
    ]
    if prior_artifact_path is not None:
        lines.append(f"prior_artifact_path: {prior_artifact_path}")
    lines.append("")
    lines.append("Read the spec and produce the implementation plan.")
    lines.append(render_prior_findings(prior_findings, round_num))
    return "\n".join(lines).rstrip() + "\n"


def build_impl_user_prompt(
    *,
    plan_path: Path,
    worktree: Path,
    ticket_key: str,
    prior_findings: list[Finding] | None,
    round_num: int,
) -> str:
    """User prompt for run_impl_session."""
    lines = [
        f"Ticket: {ticket_key}",
        f"Plan: {plan_path}",
        f"Worktree: {worktree}",
        f"Round: {round_num} of at most 3.",
        "",
        "Read the plan and implement it inside the worktree.",
    ]
    lines.append(render_prior_findings(prior_findings, round_num))
    return "\n".join(lines).rstrip() + "\n"
```

Note: `Finding.location` is used. Verify on Read that the Finding model has a `location` field (it does — Phase 4 added it; if the name differs, e.g., `file_path`/`line`, adapt accordingly).

- [ ] **Step 2: Verify the Finding field name**

Run: `grep -n "class Finding" src/smith_acp/protocol/finding.py && head -40 src/smith_acp/protocol/finding.py`

If the field is not `location`, swap `f.location` for the correct name (likely something like `f.path` or `f.file`). Update both `render_prior_findings` and the test below.

- [ ] **Step 3: Write `tests/services/smith_impl/test_prompts.py`**

```python
"""Tests for smith-impl gate prompts."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import Finding
from smith_acp.services.smith_impl.prompts import (
    IMPL_SYSTEM_PROMPT_CONFIDENT,
    IMPL_SYSTEM_PROMPT_DEFAULT,
    PLAN_SYSTEM_PROMPT,
    SPEC_SYSTEM_PROMPT,
    build_impl_user_prompt,
    build_plan_user_prompt,
    build_spec_user_prompt,
    render_prior_findings,
)


def _finding(severity: str = "high") -> Finding:
    """Minimal Finding for tests — adapt fields if the model differs."""
    return Finding(
        severity=severity,  # pyright: ignore[reportArgumentType]
        confidence=90,
        location="src/foo.py:42",
        description="missing null check",
    )


class TestRenderPriorFindings:
    def test_empty_on_round_one(self) -> None:
        assert render_prior_findings(None, 1) == ""

    def test_empty_when_no_high_severity(self) -> None:
        assert render_prior_findings([_finding(severity="low")], 2) == ""

    def test_renders_high_severity_findings(self) -> None:
        text = render_prior_findings([_finding()], 2)
        assert "Anderson's findings from round 1" in text
        assert "src/foo.py:42" in text
        assert "missing null check" in text


class TestSpecUserPrompt:
    def test_round_one_no_findings_section(self) -> None:
        prompt = build_spec_user_prompt(
            brief_path=Path("/wt/brief.md"),
            ticket_key="APP-1",
            prior_artifact_path=None,
            prior_findings=None,
            round_num=1,
        )
        assert "APP-1" in prompt
        assert "brief.md" in prompt
        assert "Anderson's findings" not in prompt
        assert "prior_artifact_path" not in prompt

    def test_round_two_includes_prior_artifact_and_findings(self) -> None:
        prompt = build_spec_user_prompt(
            brief_path=Path("/wt/brief.md"),
            ticket_key="APP-1",
            prior_artifact_path=Path("/repo/docs/spec.md"),
            prior_findings=[_finding()],
            round_num=2,
        )
        assert "/repo/docs/spec.md" in prompt
        assert "Anderson's findings from round 1" in prompt


class TestPlanUserPrompt:
    def test_round_one(self) -> None:
        prompt = build_plan_user_prompt(
            spec_path=Path("/repo/docs/spec.md"),
            ticket_key="APP-1",
            prior_artifact_path=None,
            prior_findings=None,
            round_num=1,
        )
        assert "spec.md" in prompt
        assert "Anderson's findings" not in prompt


class TestImplUserPrompt:
    def test_round_one(self) -> None:
        prompt = build_impl_user_prompt(
            plan_path=Path("/repo/docs/plan.md"),
            worktree=Path("/wt"),
            ticket_key="APP-1",
            prior_findings=None,
            round_num=1,
        )
        assert "plan.md" in prompt
        assert "/wt" in prompt
        assert "Anderson's findings" not in prompt

    def test_round_two_with_findings(self) -> None:
        prompt = build_impl_user_prompt(
            plan_path=Path("/repo/docs/plan.md"),
            worktree=Path("/wt"),
            ticket_key="APP-1",
            prior_findings=[_finding()],
            round_num=2,
        )
        assert "Anderson's findings from round 1" in prompt


class TestSystemPrompts:
    def test_spec_prompt_mentions_brainstorming(self) -> None:
        assert "brainstorming" in SPEC_SYSTEM_PROMPT

    def test_plan_prompt_mentions_writing_plans(self) -> None:
        assert "writing-plans" in PLAN_SYSTEM_PROMPT

    def test_impl_default_mentions_quality_check(self) -> None:
        assert "quality-check.sh" in IMPL_SYSTEM_PROMPT_DEFAULT
        assert "Iterate until it passes" in IMPL_SYSTEM_PROMPT_DEFAULT

    def test_impl_confident_skips_quality_check(self) -> None:
        assert "skip the `./quality-check.sh` loop" in IMPL_SYSTEM_PROMPT_CONFIDENT
        assert "CONFIDENT" in IMPL_SYSTEM_PROMPT_CONFIDENT
```

- [ ] **Step 4: Run tests**

Run: `uv run pytest tests/services/smith_impl/test_prompts.py -q`

Expected: PASS. If the `Finding` model doesn't accept these constructor args, adjust `_finding` to match and update the prompts/tests accordingly.

- [ ] **Step 5: Commit**

```bash
git add src/smith_acp/services/smith_impl/prompts.py tests/services/smith_impl/test_prompts.py
git commit -m "Phase 5.5 P5.5-T2: smith-impl gate prompts + render_prior_findings"
```

---

### Task 3: `spec_session.py`

**Files:**
- Create: `src/smith_acp/services/smith_impl/spec_session.py`
- Create: `tests/services/smith_impl/test_spec_session.py`

- [ ] **Step 1: Write `spec_session.py`**

```python
"""run_spec_session — Smith's holistic spec-production session.

One agentic session per round. The agent reads the brief, examines the
target repo, and writes (or revises) the spec at a path of its choosing
under `docs/superpowers/specs/`. Returns the spec path.
"""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from smith_acp.protocol import Finding
from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.services.smith_impl.prompts import (
    SPEC_SYSTEM_PROMPT,
    build_spec_user_prompt,
)
from smith_acp.shared.llm_client import LlmClient


class _SpecSessionOutput(BaseModel):
    """Smith's reply from one spec session."""
    model_config = STRICT_CONFIG

    artifact_path: str = Field(..., min_length=1)


async def run_spec_session(
    *,
    brief_path: Path,
    ticket_key: str,
    target_repo: Path,
    prior_artifact_path: Path | None,
    prior_findings: list[Finding] | None,
    round_num: int,
    llm: LlmClient,
) -> Path:
    """Run one round of Smith's spec session; return the produced spec path."""
    user_prompt = build_spec_user_prompt(
        brief_path=brief_path,
        ticket_key=ticket_key,
        prior_artifact_path=prior_artifact_path,
        prior_findings=prior_findings,
        round_num=round_num,
    )
    output = await llm.run_agentic_session(
        system=SPEC_SYSTEM_PROMPT,
        user=user_prompt,
        cwd=target_repo,
        output_type=_SpecSessionOutput,
    )
    return Path(output.artifact_path)
```

- [ ] **Step 2: Write `tests/services/smith_impl/test_spec_session.py`**

```python
"""Tests for run_spec_session."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding
from smith_acp.services.smith_impl.spec_session import (
    _SpecSessionOutput,  # pyright: ignore[reportPrivateUsage]
    run_spec_session,
)
from smith_acp.shared import FakeLlmClient


def _finding() -> Finding:
    return Finding(
        severity="high",  # pyright: ignore[reportArgumentType]
        confidence=90,
        location="docs/spec.md",
        description="DoD ambiguous",
    )


class TestRunSpecSession:
    @pytest.mark.asyncio
    async def test_round_one_returns_artifact_path(self, tmp_path: Path) -> None:
        result_path = tmp_path / "docs/spec.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _SpecSessionOutput(artifact_path=str(result_path))),
        ])
        out = await run_spec_session(
            brief_path=tmp_path / "brief.md",
            ticket_key="APP-42",
            target_repo=tmp_path,
            prior_artifact_path=None,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        assert out == result_path
        assert len(llm.session_calls) == 1

    @pytest.mark.asyncio
    async def test_round_two_includes_prior_findings_in_prompt(
        self, tmp_path: Path,
    ) -> None:
        result_path = tmp_path / "docs/spec.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("Anderson's findings", _SpecSessionOutput(artifact_path=str(result_path))),
        ])
        await run_spec_session(
            brief_path=tmp_path / "brief.md",
            ticket_key="APP-42",
            target_repo=tmp_path,
            prior_artifact_path=result_path,
            prior_findings=[_finding()],
            round_num=2,
            llm=llm,
        )
        assert len(llm.session_calls) == 1
        prompt = llm.session_calls[0].user
        assert "Anderson's findings from round 1" in prompt
        assert str(result_path) in prompt

    @pytest.mark.asyncio
    async def test_uses_agentic_session_not_call(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _SpecSessionOutput(artifact_path=str(tmp_path / "s.md"))),
        ])
        await run_spec_session(
            brief_path=tmp_path / "b.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            prior_artifact_path=None,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        assert len(llm.session_calls) == 1
        assert len(llm.calls) == 0
```

- [ ] **Step 3: Run tests**

Run: `uv run pytest tests/services/smith_impl/test_spec_session.py -q`

Expected: PASS.

- [ ] **Step 4: Commit**

```bash
git add src/smith_acp/services/smith_impl/spec_session.py tests/services/smith_impl/test_spec_session.py
git commit -m "Phase 5.5 P5.5-T3: spec_session.py — holistic spec production"
```

---

### Task 4: `plan_session.py`

**Files:**
- Create: `src/smith_acp/services/smith_impl/plan_session.py`
- Create: `tests/services/smith_impl/test_plan_session.py`

- [ ] **Step 1: Write `plan_session.py`**

```python
"""run_plan_session — Smith's holistic plan-production session.

One agentic session per round. The agent reads the spec, examines the
target repo, and writes (or revises) the plan at a path of its choosing
under `docs/superpowers/plans/`. Returns the plan path.
"""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from smith_acp.protocol import Finding
from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.services.smith_impl.prompts import (
    PLAN_SYSTEM_PROMPT,
    build_plan_user_prompt,
)
from smith_acp.shared.llm_client import LlmClient


class _PlanSessionOutput(BaseModel):
    """Smith's reply from one plan session."""
    model_config = STRICT_CONFIG

    artifact_path: str = Field(..., min_length=1)


async def run_plan_session(
    *,
    spec_path: Path,
    ticket_key: str,
    target_repo: Path,
    prior_artifact_path: Path | None,
    prior_findings: list[Finding] | None,
    round_num: int,
    llm: LlmClient,
) -> Path:
    """Run one round of Smith's plan session; return the produced plan path."""
    user_prompt = build_plan_user_prompt(
        spec_path=spec_path,
        ticket_key=ticket_key,
        prior_artifact_path=prior_artifact_path,
        prior_findings=prior_findings,
        round_num=round_num,
    )
    output = await llm.run_agentic_session(
        system=PLAN_SYSTEM_PROMPT,
        user=user_prompt,
        cwd=target_repo,
        output_type=_PlanSessionOutput,
    )
    return Path(output.artifact_path)
```

- [ ] **Step 2: Write `tests/services/smith_impl/test_plan_session.py`**

Pattern identical to test_spec_session, swap "spec" → "plan":

```python
"""Tests for run_plan_session."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding
from smith_acp.services.smith_impl.plan_session import (
    _PlanSessionOutput,  # pyright: ignore[reportPrivateUsage]
    run_plan_session,
)
from smith_acp.shared import FakeLlmClient


def _finding() -> Finding:
    return Finding(
        severity="high",  # pyright: ignore[reportArgumentType]
        confidence=90,
        location="docs/plan.md",
        description="task 3 missing test step",
    )


class TestRunPlanSession:
    @pytest.mark.asyncio
    async def test_round_one_returns_artifact_path(self, tmp_path: Path) -> None:
        result_path = tmp_path / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _PlanSessionOutput(artifact_path=str(result_path))),
        ])
        out = await run_plan_session(
            spec_path=tmp_path / "spec.md",
            ticket_key="APP-42",
            target_repo=tmp_path,
            prior_artifact_path=None,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        assert out == result_path

    @pytest.mark.asyncio
    async def test_round_two_includes_prior_findings(self, tmp_path: Path) -> None:
        result_path = tmp_path / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("Anderson's findings", _PlanSessionOutput(artifact_path=str(result_path))),
        ])
        await run_plan_session(
            spec_path=tmp_path / "spec.md",
            ticket_key="APP-42",
            target_repo=tmp_path,
            prior_artifact_path=result_path,
            prior_findings=[_finding()],
            round_num=2,
            llm=llm,
        )
        prompt = llm.session_calls[0].user
        assert "Anderson's findings from round 1" in prompt

    @pytest.mark.asyncio
    async def test_uses_agentic_session_not_call(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _PlanSessionOutput(artifact_path=str(tmp_path / "p.md"))),
        ])
        await run_plan_session(
            spec_path=tmp_path / "s.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            prior_artifact_path=None,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        assert len(llm.calls) == 0
```

- [ ] **Step 3: Run tests + commit**

```bash
uv run pytest tests/services/smith_impl/test_plan_session.py -q
git add src/smith_acp/services/smith_impl/plan_session.py tests/services/smith_impl/test_plan_session.py
git commit -m "Phase 5.5 P5.5-T4: plan_session.py — holistic plan production"
```

---

### Task 5: `impl_session.py` (with `confident` flag)

**Files:**
- Create: `src/smith_acp/services/smith_impl/impl_session.py`
- Create: `tests/services/smith_impl/test_impl_session.py`

- [ ] **Step 1: Write `impl_session.py`**

```python
"""run_impl_session — Smith's holistic implementation session.

One agentic session per round. The agent reads the plan, makes edits in
the worktree, and (if not confident) iterates ./quality-check.sh until
clean. Returns None — the worktree is the artifact.

The confident flag picks which system prompt the agent sees:
  - default: instructed to run ./quality-check.sh and iterate
  - confident: instructed to skip quality-check and trust the edits
"""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from smith_acp.protocol import Finding
from smith_acp.protocol._base import STRICT_CONFIG
from smith_acp.services.smith_impl.prompts import (
    IMPL_SYSTEM_PROMPT_CONFIDENT,
    IMPL_SYSTEM_PROMPT_DEFAULT,
    build_impl_user_prompt,
)
from smith_acp.shared.llm_client import LlmClient


class _ImplSessionOutput(BaseModel):
    """Smith's reply from one impl session."""
    model_config = STRICT_CONFIG

    summary: str = Field(default="")
    files_edited: list[str] = Field(default_factory=lambda: [])


async def run_impl_session(
    *,
    plan_path: Path,
    ticket_key: str,
    worktree: Path,
    confident: bool,
    prior_findings: list[Finding] | None,
    round_num: int,
    llm: LlmClient,
) -> None:
    """Run one round of Smith's impl session. Returns None (worktree IS the artifact)."""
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
    await llm.run_agentic_session(
        system=system,
        user=user_prompt,
        cwd=worktree,
        output_type=_ImplSessionOutput,
    )
    return None
```

- [ ] **Step 2: Write `tests/services/smith_impl/test_impl_session.py`**

```python
"""Tests for run_impl_session."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding
from smith_acp.services.smith_impl.impl_session import (
    _ImplSessionOutput,  # pyright: ignore[reportPrivateUsage]
    run_impl_session,
)
from smith_acp.shared import FakeLlmClient


def _finding() -> Finding:
    return Finding(
        severity="high",  # pyright: ignore[reportArgumentType]
        confidence=90,
        location="src/foo.py:1",
        description="null deref",
    )


def _output() -> _ImplSessionOutput:
    return _ImplSessionOutput(summary="done", files_edited=["src/foo.py"])


class TestRunImplSession:
    @pytest.mark.asyncio
    async def test_default_mode_uses_quality_check_prompt(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _output()),
        ])
        await run_impl_session(
            plan_path=tmp_path / "plan.md",
            ticket_key="APP-42",
            worktree=tmp_path,
            confident=False,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        assert len(llm.session_calls) == 1
        system = llm.session_calls[0].system
        assert "quality-check.sh" in system
        assert "Iterate until it passes" in system

    @pytest.mark.asyncio
    async def test_confident_mode_skips_quality_check(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _output()),
        ])
        await run_impl_session(
            plan_path=tmp_path / "plan.md",
            ticket_key="APP-42",
            worktree=tmp_path,
            confident=True,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        system = llm.session_calls[0].system
        assert "skip the `./quality-check.sh` loop" in system

    @pytest.mark.asyncio
    async def test_round_two_includes_prior_findings(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[
            ("Anderson's findings", _output()),
        ])
        await run_impl_session(
            plan_path=tmp_path / "plan.md",
            ticket_key="APP-42",
            worktree=tmp_path,
            confident=False,
            prior_findings=[_finding()],
            round_num=2,
            llm=llm,
        )
        prompt = llm.session_calls[0].user
        assert "Anderson's findings from round 1" in prompt

    @pytest.mark.asyncio
    async def test_returns_none(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _output()),
        ])
        result = await run_impl_session(
            plan_path=tmp_path / "p.md",
            ticket_key="APP-1",
            worktree=tmp_path,
            confident=False,
            prior_findings=None,
            round_num=1,
            llm=llm,
        )
        assert result is None
```

- [ ] **Step 3: Run tests + commit**

```bash
uv run pytest tests/services/smith_impl/test_impl_session.py -q
git add src/smith_acp/services/smith_impl/impl_session.py tests/services/smith_impl/test_impl_session.py
git commit -m "Phase 5.5 P5.5-T5: impl_session.py — holistic impl with confident flag"
```

---

### Task 6: Reshape `gate_with_anderson_loop`

**Files:**
- Modify: `src/smith_acp/services/smith_impl/anderson_loop.py`
- Modify: `tests/services/smith_impl/test_anderson_loop.py`

This task changes the helper's signature. Gate sites (`spec_gate`, `plan_gate`, `impl_gate`) will break temporarily; T7–T9 fix them.

- [ ] **Step 1: Rewrite `anderson_loop.py`**

```python
"""gate_with_anderson_loop — drives a per-round agentic gate session.

Each round:
  1. session_fn(prior_findings, round_num, prior_artifact) → Path | None
  2. anderson_factory.invoke(build_review_input(round_num)) → ReviewFindings
  3. if no high-severity findings: return the artifact
  4. otherwise, carry findings into the next round

The round-cap of 3 and the convergence rule (no high-severity findings)
live here — drift-proof.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

from smith_acp.protocol import AndersonInput, Finding, ReviewFindings
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.shared.anderson_factory import AndersonFactory

_MAX_ROUNDS = 3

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
    """Run up to 3 (session → Anderson) rounds. Raise on no convergence."""
    findings: list[Finding] | None = None
    artifact: Path | None = None
    for round_num in range(1, _MAX_ROUNDS + 1):
        artifact = await session_fn(findings, round_num, artifact)
        result = await anderson_factory.invoke(build_review_input(round_num))
        if not isinstance(result, ReviewFindings):
            raise GateStuckError(
                gate=gate_name,
                rounds=round_num,
                reason=(
                    f"unexpected non-review output from anderson: "
                    f"{type(result).__name__}"
                ),
            )
        high_sev = [f for f in result.findings if f.severity == "high"]
        if not high_sev:
            return artifact
        if round_num == _MAX_ROUNDS:
            raise GateStuckError(
                gate=gate_name,
                rounds=round_num,
                reason=(
                    f"{len(high_sev)} high-severity finding(s) remain"
                    f" after {_MAX_ROUNDS} rounds"
                ),
            )
        findings = result.findings
    raise AssertionError("loop fell through")
```

- [ ] **Step 2: Rewrite `tests/services/smith_impl/test_anderson_loop.py`**

```python
"""Tests for gate_with_anderson_loop."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

import pytest

from smith_acp.protocol import (
    AndersonInput,
    Finding,
    ReviewFindings,
    SpecReviewInput,
)
from smith_acp.services.smith_impl.anderson_loop import (
    gate_with_anderson_loop,
)
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _input(tmp_path: Path) -> AndersonInput:
    return SpecReviewInput(
        mode="spec",
        artifact_path=tmp_path / "spec.md",
        target_repo=tmp_path,
        round=1,
    )


def _finding(severity: str = "high") -> Finding:
    return Finding(
        severity=severity,  # pyright: ignore[reportArgumentType]
        confidence=90,
        location="docs/spec.md",
        description="DoD ambiguous",
    )


def _make_session_fn(
    calls: list[tuple[list[Finding] | None, int, Path | None]],
    return_path: Path,
) -> Callable[
    [list[Finding] | None, int, Path | None], Awaitable[Path | None],
]:
    async def session_fn(
        prior_findings: list[Finding] | None,
        round_num: int,
        prior_artifact: Path | None,
    ) -> Path | None:
        calls.append((prior_findings, round_num, prior_artifact))
        return return_path
    return session_fn


class TestGateWithAndersonLoop:
    @pytest.mark.asyncio
    async def test_round_one_empty_findings_returns_artifact(
        self, tmp_path: Path,
    ) -> None:
        artifact = tmp_path / "spec.md"
        calls: list[tuple[list[Finding] | None, int, Path | None]] = []
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="spec", findings=ReviewFindings(mode="review", findings=[]),
        )
        result = await gate_with_anderson_loop(
            gate_name="spec",
            session_fn=_make_session_fn(calls, artifact),
            build_review_input=lambda _r: _input(tmp_path),
            anderson_factory=anderson,
        )
        assert result == artifact
        assert len(calls) == 1
        assert calls[0] == (None, 1, None)

    @pytest.mark.asyncio
    async def test_revises_with_prior_artifact_and_findings(
        self, tmp_path: Path,
    ) -> None:
        artifact = tmp_path / "spec.md"
        calls: list[tuple[list[Finding] | None, int, Path | None]] = []
        anderson = FakeAndersonFactory()
        anderson.register_review_queue(
            mode="spec",
            findings_list=[
                ReviewFindings(mode="review", findings=[_finding()]),
                ReviewFindings(mode="review", findings=[]),
            ],
        )
        result = await gate_with_anderson_loop(
            gate_name="spec",
            session_fn=_make_session_fn(calls, artifact),
            build_review_input=lambda _r: _input(tmp_path),
            anderson_factory=anderson,
        )
        assert result == artifact
        assert len(calls) == 2
        assert calls[0] == (None, 1, None)
        assert calls[1][1] == 2
        assert calls[1][2] == artifact
        assert calls[1][0] is not None and calls[1][0][0].severity == "high"

    @pytest.mark.asyncio
    async def test_three_rounds_still_high_raises_stuck(
        self, tmp_path: Path,
    ) -> None:
        artifact = tmp_path / "spec.md"
        calls: list[tuple[list[Finding] | None, int, Path | None]] = []
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="spec",
            findings=ReviewFindings(mode="review", findings=[_finding()]),
        )
        with pytest.raises(GateStuckError) as exc_info:
            await gate_with_anderson_loop(
                gate_name="spec",
                session_fn=_make_session_fn(calls, artifact),
                build_review_input=lambda _r: _input(tmp_path),
                anderson_factory=anderson,
            )
        assert exc_info.value.gate == "spec"
        assert exc_info.value.rounds == 3
        assert len(calls) == 3

    @pytest.mark.asyncio
    async def test_non_review_findings_raises_stuck(self, tmp_path: Path) -> None:
        """If Anderson returns a non-ReviewFindings shape, fail fast."""
        from smith_acp.protocol import FixerReviewOutput
        artifact = tmp_path / "spec.md"
        calls: list[tuple[list[Finding] | None, int, Path | None]] = []
        anderson = FakeAndersonFactory()
        # Pre-register a wrong-type response by using register_review with a
        # FixerReviewOutput — we have to bypass the factory's default. The
        # simplest way: register an empty review, but force the test by
        # constructing a custom fake.

        class WrongFake:
            async def invoke(self, input: AndersonInput) -> object:  # type: ignore[override]
                del input
                return FixerReviewOutput(
                    mode="fixer-review", thread_validations=[],
                )

        with pytest.raises(GateStuckError) as exc_info:
            await gate_with_anderson_loop(
                gate_name="spec",
                session_fn=_make_session_fn(calls, artifact),
                build_review_input=lambda _r: _input(tmp_path),
                anderson_factory=WrongFake(),  # type: ignore[arg-type]
            )
        assert "non-review output" in exc_info.value.reason
```

- [ ] **Step 3: Run anderson_loop tests in isolation**

Run: `uv run pytest tests/services/smith_impl/test_anderson_loop.py -q`

Expected: PASS. The gate-site tests (`test_spec_gate.py`, etc.) will fail at this point — that's expected; T7–T9 fix them.

- [ ] **Step 4: Commit (even if other tests break)**

```bash
git add src/smith_acp/services/smith_impl/anderson_loop.py tests/services/smith_impl/test_anderson_loop.py
git commit -m "Phase 5.5 P5.5-T6: reshape gate_with_anderson_loop (session_fn + prior_artifact)"
```

The commit message acknowledges other tests are temporarily broken (matches the Phase 4.5 T3 cadence).

---

### Task 7: Rewire `spec_gate.py`

**Files:**
- Modify: `src/smith_acp/services/smith_impl/spec_gate.py`
- Modify: `tests/services/smith_impl/test_spec_gate.py`

- [ ] **Step 1: Rewrite `spec_gate.py`**

```python
"""gate_spec — drive run_spec_session through Anderson's review loop."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import AndersonInput, Finding, SpecReviewInput
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.spec_session import run_spec_session
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient


async def gate_spec(
    *,
    brief_path: Path,
    ticket_key: str,
    target_repo: Path,
    llm: LlmClient,
    anderson_factory: AndersonFactory,
) -> Path:
    """Produce a converged spec markdown artifact."""
    async def session_fn(
        prior_findings: list[Finding] | None,
        round_num: int,
        prior_artifact: Path | None,
    ) -> Path:
        return await run_spec_session(
            brief_path=brief_path,
            ticket_key=ticket_key,
            target_repo=target_repo,
            prior_artifact_path=prior_artifact,
            prior_findings=prior_findings,
            round_num=round_num,
            llm=llm,
        )

    def build_input(round_num: int) -> AndersonInput:
        # The artifact_path on round 1 isn't known yet — Anderson re-reads via
        # the worktree. We pass the brief's parent as a placeholder.
        return SpecReviewInput(
            mode="spec",
            artifact_path=brief_path.parent,
            target_repo=target_repo,
            round=round_num,
        )

    result = await gate_with_anderson_loop(
        gate_name="spec",
        session_fn=session_fn,
        build_review_input=build_input,
        anderson_factory=anderson_factory,
    )
    assert result is not None, "spec_gate must return a Path"
    return result
```

Note: `build_input` passes `brief_path.parent` because `SpecReviewInput.artifact_path` is required but the actual spec lives somewhere the agent picked. For Phase 5.5 the artifact_path field is a hint for Anderson's user prompt, not a strict path — Anderson's spec_mode is now agentic and reads files via its own tools. The cleaner long-term fix is to thread the produced spec_path into `build_input`, which T10 will reconsider if needed. For now, leave the placeholder; the test asserts on outcome shape.

Actually, on reflection — the agent should know where to find the spec. Let's thread the artifact through `build_input` using a closure on the captured `artifact` from the loop. Use a list-of-one to bypass closure-late-binding:

```python
captured_artifact: list[Path | None] = [None]

async def session_fn(
    prior_findings: list[Finding] | None,
    round_num: int,
    prior_artifact: Path | None,
) -> Path:
    spec_path = await run_spec_session(...)
    captured_artifact[0] = spec_path
    return spec_path

def build_input(round_num: int) -> AndersonInput:
    # On round 1 (after session_fn runs), captured_artifact[0] is set.
    # On round >= 2, it's the most recent spec_path.
    return SpecReviewInput(
        mode="spec",
        artifact_path=captured_artifact[0] or brief_path.parent,
        target_repo=target_repo,
        round=round_num,
    )
```

Final `gate_spec`:

```python
"""gate_spec — drive run_spec_session through Anderson's review loop."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import AndersonInput, Finding, SpecReviewInput
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.spec_session import run_spec_session
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient


async def gate_spec(
    *,
    brief_path: Path,
    ticket_key: str,
    target_repo: Path,
    llm: LlmClient,
    anderson_factory: AndersonFactory,
) -> Path:
    """Produce a converged spec markdown artifact."""
    captured: list[Path | None] = [None]

    async def session_fn(
        prior_findings: list[Finding] | None,
        round_num: int,
        prior_artifact: Path | None,
    ) -> Path:
        spec_path = await run_spec_session(
            brief_path=brief_path,
            ticket_key=ticket_key,
            target_repo=target_repo,
            prior_artifact_path=prior_artifact,
            prior_findings=prior_findings,
            round_num=round_num,
            llm=llm,
        )
        captured[0] = spec_path
        return spec_path

    def build_input(round_num: int) -> AndersonInput:
        artifact = captured[0] or brief_path.parent
        return SpecReviewInput(
            mode="spec",
            artifact_path=artifact,
            target_repo=target_repo,
            round=round_num,
        )

    result = await gate_with_anderson_loop(
        gate_name="spec",
        session_fn=session_fn,
        build_review_input=build_input,
        anderson_factory=anderson_factory,
    )
    assert result is not None, "spec_gate must return a Path"
    return result
```

- [ ] **Step 2: Rewrite `tests/services/smith_impl/test_spec_gate.py`**

```python
"""Tests for gate_spec — drives spec session through Anderson loop."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding, ReviewFindings
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.services.smith_impl.spec_gate import gate_spec
from smith_acp.services.smith_impl.spec_session import (
    _SpecSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.shared import FakeLlmClient
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _finding() -> Finding:
    return Finding(
        severity="high",  # pyright: ignore[reportArgumentType]
        confidence=90,
        location="docs/spec.md",
        description="DoD ambiguous",
    )


class TestGateSpec:
    @pytest.mark.asyncio
    async def test_one_round_returns_spec_path(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "docs/spec.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _SpecSessionOutput(artifact_path=str(spec_path))),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="spec", findings=ReviewFindings(mode="review", findings=[]),
        )
        result = await gate_spec(
            brief_path=tmp_path / "brief.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            llm=llm,
            anderson_factory=anderson,
        )
        assert result == spec_path

    @pytest.mark.asyncio
    async def test_two_rounds_high_then_empty_returns_after_revision(
        self, tmp_path: Path,
    ) -> None:
        spec_path = tmp_path / "docs/spec.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("Anderson's findings", _SpecSessionOutput(artifact_path=str(spec_path))),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review_queue(
            mode="spec",
            findings_list=[
                ReviewFindings(mode="review", findings=[_finding()]),
                ReviewFindings(mode="review", findings=[]),
            ],
        )
        result = await gate_spec(
            brief_path=tmp_path / "brief.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            llm=llm,
            anderson_factory=anderson,
        )
        assert result == spec_path
        assert len(llm.session_calls) == 2

    @pytest.mark.asyncio
    async def test_three_rounds_still_high_raises_stuck(
        self, tmp_path: Path,
    ) -> None:
        spec_path = tmp_path / "docs/spec.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("Anderson's findings", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("Anderson's findings", _SpecSessionOutput(artifact_path=str(spec_path))),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="spec",
            findings=ReviewFindings(mode="review", findings=[_finding()]),
        )
        with pytest.raises(GateStuckError) as exc_info:
            await gate_spec(
                brief_path=tmp_path / "brief.md",
                ticket_key="APP-1",
                target_repo=tmp_path,
                llm=llm,
                anderson_factory=anderson,
            )
        assert exc_info.value.gate == "spec"
```

- [ ] **Step 3: Run + commit**

```bash
uv run pytest tests/services/smith_impl/test_spec_gate.py tests/services/smith_impl/test_anderson_loop.py -q
git add src/smith_acp/services/smith_impl/spec_gate.py tests/services/smith_impl/test_spec_gate.py
git commit -m "Phase 5.5 P5.5-T7: rewire gate_spec to session_fn pattern"
```

---

### Task 8: Rewire `plan_gate.py`

**Files:**
- Modify: `src/smith_acp/services/smith_impl/plan_gate.py`
- Modify: `tests/services/smith_impl/test_plan_gate.py`

- [ ] **Step 1: Rewrite `plan_gate.py`** (parallel to spec_gate; swap "spec" → "plan", reads spec_path instead of brief_path):

```python
"""gate_plan — drive run_plan_session through Anderson's review loop."""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import AndersonInput, Finding, PlanReviewInput
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.plan_session import run_plan_session
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient


async def gate_plan(
    *,
    spec_path: Path,
    ticket_key: str,
    target_repo: Path,
    llm: LlmClient,
    anderson_factory: AndersonFactory,
) -> Path:
    """Produce a converged implementation plan."""
    captured: list[Path | None] = [None]

    async def session_fn(
        prior_findings: list[Finding] | None,
        round_num: int,
        prior_artifact: Path | None,
    ) -> Path:
        plan_path = await run_plan_session(
            spec_path=spec_path,
            ticket_key=ticket_key,
            target_repo=target_repo,
            prior_artifact_path=prior_artifact,
            prior_findings=prior_findings,
            round_num=round_num,
            llm=llm,
        )
        captured[0] = plan_path
        return plan_path

    def build_input(round_num: int) -> AndersonInput:
        artifact = captured[0] or spec_path.parent
        return PlanReviewInput(
            mode="plan",
            artifact_path=artifact,
            target_repo=target_repo,
            round=round_num,
        )

    result = await gate_with_anderson_loop(
        gate_name="plan",
        session_fn=session_fn,
        build_review_input=build_input,
        anderson_factory=anderson_factory,
    )
    assert result is not None, "plan_gate must return a Path"
    return result
```

- [ ] **Step 2: Rewrite `tests/services/smith_impl/test_plan_gate.py`** (parallel to test_spec_gate, swap "spec" → "plan"):

```python
"""Tests for gate_plan."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding, ReviewFindings
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.services.smith_impl.plan_gate import gate_plan
from smith_acp.services.smith_impl.plan_session import (
    _PlanSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.shared import FakeLlmClient
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _finding() -> Finding:
    return Finding(
        severity="high",  # pyright: ignore[reportArgumentType]
        confidence=90,
        location="docs/plan.md",
        description="task 3 missing test step",
    )


class TestGatePlan:
    @pytest.mark.asyncio
    async def test_one_round_returns_plan_path(self, tmp_path: Path) -> None:
        plan_path = tmp_path / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _PlanSessionOutput(artifact_path=str(plan_path))),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="plan", findings=ReviewFindings(mode="review", findings=[]),
        )
        result = await gate_plan(
            spec_path=tmp_path / "spec.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            llm=llm,
            anderson_factory=anderson,
        )
        assert result == plan_path

    @pytest.mark.asyncio
    async def test_three_rounds_still_high_raises_stuck(
        self, tmp_path: Path,
    ) -> None:
        plan_path = tmp_path / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _PlanSessionOutput(artifact_path=str(plan_path))),
            ("Anderson's findings", _PlanSessionOutput(artifact_path=str(plan_path))),
            ("Anderson's findings", _PlanSessionOutput(artifact_path=str(plan_path))),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="plan",
            findings=ReviewFindings(mode="review", findings=[_finding()]),
        )
        with pytest.raises(GateStuckError) as exc_info:
            await gate_plan(
                spec_path=tmp_path / "spec.md",
                ticket_key="APP-1",
                target_repo=tmp_path,
                llm=llm,
                anderson_factory=anderson,
            )
        assert exc_info.value.gate == "plan"
```

- [ ] **Step 3: Run + commit**

```bash
uv run pytest tests/services/smith_impl/test_plan_gate.py -q
git add src/smith_acp/services/smith_impl/plan_gate.py tests/services/smith_impl/test_plan_gate.py
git commit -m "Phase 5.5 P5.5-T8: rewire gate_plan to session_fn pattern"
```

---

### Task 9: Rewire `impl_gate.py`

**Files:**
- Modify: `src/smith_acp/services/smith_impl/impl_gate.py`
- Modify: `tests/services/smith_impl/test_impl_gate.py`

`gate_impl` keeps `WorktreeBaseliner` to compute `git_range` ONCE before the loop.

- [ ] **Step 1: Rewrite `impl_gate.py`**

```python
"""gate_impl — drive run_impl_session through Anderson's diff-review loop.

git_range is computed ONCE before the loop (the baseline doesn't shift
between revision rounds within the same worktree).
"""
from __future__ import annotations

from pathlib import Path

from smith_acp.protocol import AndersonInput, DiffReviewInput, Finding
from smith_acp.services.smith_impl.anderson_loop import gate_with_anderson_loop
from smith_acp.services.smith_impl.impl_session import run_impl_session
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
) -> None:
    """Implement the plan; Anderson reviews the diff; iterate up to 3 rounds."""
    git_range = await baseliner.derive_git_range(worktree=worktree)

    async def session_fn(
        prior_findings: list[Finding] | None,
        round_num: int,
        prior_artifact: Path | None,
    ) -> None:
        del prior_artifact   # impl gate has no separate artifact — worktree IS the artifact
        await run_impl_session(
            plan_path=plan_path,
            ticket_key=ticket_key,
            worktree=worktree,
            confident=confident,
            prior_findings=prior_findings,
            round_num=round_num,
            llm=llm,
        )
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
```

- [ ] **Step 2: Rewrite `tests/services/smith_impl/test_impl_gate.py`**

```python
"""Tests for gate_impl — drives impl session through Anderson diff-review loop."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import Finding, ReviewFindings
from smith_acp.services.smith_impl.gate_stuck_error import GateStuckError
from smith_acp.services.smith_impl.impl_gate import gate_impl
from smith_acp.services.smith_impl.impl_session import (
    _ImplSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.worktree_baseliner import FakeWorktreeBaseliner
from smith_acp.shared import FakeLlmClient
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _finding() -> Finding:
    return Finding(
        severity="high",  # pyright: ignore[reportArgumentType]
        confidence=90,
        location="src/foo.py:42",
        description="null deref",
    )


def _impl_output() -> _ImplSessionOutput:
    return _ImplSessionOutput(summary="done", files_edited=["src/foo.py"])


class TestGateImpl:
    @pytest.mark.asyncio
    async def test_one_round_succeeds(self, tmp_path: Path) -> None:
        llm = FakeLlmClient(agentic_session_script=[("APP-1", _impl_output())])
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="diff", findings=ReviewFindings(mode="review", findings=[]),
        )
        await gate_impl(
            plan_path=tmp_path / "plan.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            worktree=tmp_path,
            confident=False,
            llm=llm,
            anderson_factory=anderson,
            baseliner=FakeWorktreeBaseliner(),
        )
        assert len(llm.session_calls) == 1

    @pytest.mark.asyncio
    async def test_three_rounds_still_high_raises_stuck(
        self, tmp_path: Path,
    ) -> None:
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-1", _impl_output()),
            ("Anderson's findings", _impl_output()),
            ("Anderson's findings", _impl_output()),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="diff",
            findings=ReviewFindings(mode="review", findings=[_finding()]),
        )
        with pytest.raises(GateStuckError) as exc_info:
            await gate_impl(
                plan_path=tmp_path / "plan.md",
                ticket_key="APP-1",
                target_repo=tmp_path,
                worktree=tmp_path,
                confident=False,
                llm=llm,
                anderson_factory=anderson,
                baseliner=FakeWorktreeBaseliner(),
            )
        assert exc_info.value.gate == "impl"

    @pytest.mark.asyncio
    async def test_confident_mode_passes_flag_to_session(
        self, tmp_path: Path,
    ) -> None:
        llm = FakeLlmClient(agentic_session_script=[("APP-1", _impl_output())])
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="diff", findings=ReviewFindings(mode="review", findings=[]),
        )
        await gate_impl(
            plan_path=tmp_path / "plan.md",
            ticket_key="APP-1",
            target_repo=tmp_path,
            worktree=tmp_path,
            confident=True,
            llm=llm,
            anderson_factory=anderson,
            baseliner=FakeWorktreeBaseliner(),
        )
        system = llm.session_calls[0].system
        assert "skip the `./quality-check.sh` loop" in system
```

- [ ] **Step 3: Verify `FakeWorktreeBaseliner` exists**

Run: `grep -n "FakeWorktreeBaseliner" src/smith_acp/services/smith_impl/worktree_baseliner.py`

If not present, add a minimal fake — but it should exist from Phase 5. If absent, paste:

```python
class FakeWorktreeBaseliner:
    """Test double — returns a canned git_range."""

    def __init__(self, git_range: str = "origin/main...HEAD") -> None:
        self._git_range = git_range

    async def derive_git_range(self, *, worktree: Path) -> str:
        del worktree
        return self._git_range
```

- [ ] **Step 4: Run + commit**

```bash
uv run pytest tests/services/smith_impl/test_impl_gate.py -q
git add src/smith_acp/services/smith_impl/impl_gate.py tests/services/smith_impl/test_impl_gate.py
git commit -m "Phase 5.5 P5.5-T9: rewire gate_impl to session_fn pattern (baseliner unchanged)"
```

---

### Task 10: Shrink `smith_impl_run` signature

**Files:**
- Modify: `src/smith_acp/services/smith_impl/run.py`
- Modify: `tests/services/test_smith_impl_run.py` (or `tests/services/smith_impl/test_run.py` — confirm path)

- [ ] **Step 1: Confirm test path**

Run: `find tests -name "test_run.py" -o -name "test_smith_impl_run.py" 2>&1 | grep -i smith_impl`

Use whichever path exists. The plan calls it `tests/services/smith_impl/test_run.py`.

- [ ] **Step 2: Rewrite `src/smith_acp/services/smith_impl/run.py`**

```python
"""smith_impl_run — top-level orchestrator for one ticket.

Workflow:
  1. claim — transition the JIRA ticket + add label
  2. enrich — produce brief.md via agentic session
  3. gate_spec — agentic spec session + Anderson spec loop
  4. gate_plan — agentic plan session + Anderson plan loop
  5. gate_impl — agentic impl session + Anderson diff loop
  6. open_pr — open the GitHub PR

Each step short-circuits on failure:
  - claim failure → "error"
  - any GateStuckError → "stuck"
  - open_pr failure → "error"

No I/O beyond what injected dependencies do.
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
from smith_acp.services.smith_impl.spec_gate import gate_spec
from smith_acp.services.smith_impl.worktree_baseliner import WorktreeBaseliner
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient


async def smith_impl_run(
    *,
    input: ImplementTicketInput,
    llm: LlmClient,
    anderson_factory: AndersonFactory,
    claimer: JiraClaimer,
    pr_opener: PrOpener,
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
            target_repo=input.target_repo,
            llm=llm,
        )
        spec_path = await gate_spec(
            brief_path=brief_path,
            ticket_key=input.ticket_key,
            target_repo=input.target_repo,
            llm=llm,
            anderson_factory=anderson_factory,
        )
        plan_path = await gate_plan(
            spec_path=spec_path,
            ticket_key=input.ticket_key,
            target_repo=input.target_repo,
            llm=llm,
            anderson_factory=anderson_factory,
        )
        await gate_impl(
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

- [ ] **Step 3: Rewrite the smith_impl_run integration test**

Find the existing test file and replace it with this integration test. The path is likely `tests/services/smith_impl/test_run.py` — confirm with the find from Step 1.

```python
"""Integration tests for smith_impl_run — full ticket lifecycle."""
from __future__ import annotations

from pathlib import Path

import pytest

from smith_acp.protocol import (
    ImplementTicketInput,
    ImplementTicketOutcome,
    ReviewFindings,
)
from smith_acp.services.smith_impl.enrich import _BriefDraft  # pyright: ignore[reportPrivateUsage]
from smith_acp.services.smith_impl.impl_session import (
    _ImplSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.jira_claimer import FakeJiraClaimer
from smith_acp.services.smith_impl.plan_session import (
    _PlanSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.pr_opener import FakePrOpener
from smith_acp.services.smith_impl.run import smith_impl_run
from smith_acp.services.smith_impl.spec_session import (
    _SpecSessionOutput,  # pyright: ignore[reportPrivateUsage]
)
from smith_acp.services.smith_impl.worktree_baseliner import FakeWorktreeBaseliner
from smith_acp.shared import FakeLlmClient
from smith_acp.shared.anderson_factory import FakeAndersonFactory


def _input(tmp_path: Path) -> ImplementTicketInput:
    target = tmp_path / "repo"
    target.mkdir()
    wt = tmp_path / "wt"
    wt.mkdir()
    return ImplementTicketInput(
        ticket_key="APP-42",
        target_repo=target,
        branch="task/APP-42",
        worktree=wt,
        confident=False,
    )


class TestSmithImplRun:
    @pytest.mark.asyncio
    async def test_happy_path_returns_success_with_pr_url(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "repo" / "docs/spec.md"
        plan_path = tmp_path / "repo" / "docs/plan.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _BriefDraft(body="brief")),
            ("APP-42", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("APP-42", _PlanSessionOutput(artifact_path=str(plan_path))),
            ("APP-42", _ImplSessionOutput(summary="done", files_edited=["src/foo.py"])),
        ])
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="spec", findings=ReviewFindings(mode="review", findings=[]),
        )
        anderson.register_review(
            mode="plan", findings=ReviewFindings(mode="review", findings=[]),
        )
        anderson.register_review(
            mode="diff", findings=ReviewFindings(mode="review", findings=[]),
        )
        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=llm,
            anderson_factory=anderson,
            claimer=FakeJiraClaimer(),
            pr_opener=FakePrOpener(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert isinstance(result, ImplementTicketOutcome)
        assert result.result == "success"
        assert result.pr_url is not None

    @pytest.mark.asyncio
    async def test_claim_failure_returns_error(self, tmp_path: Path) -> None:
        claimer = FakeJiraClaimer()
        claimer.fail_next("ticket already in-progress")
        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=FakeLlmClient(),
            anderson_factory=FakeAndersonFactory(),
            claimer=claimer,
            pr_opener=FakePrOpener(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert result.result == "error"
        assert "claim failed" in (result.reason or "")

    @pytest.mark.asyncio
    async def test_spec_gate_stuck_returns_stuck(self, tmp_path: Path) -> None:
        spec_path = tmp_path / "repo" / "docs/spec.md"
        llm = FakeLlmClient(agentic_session_script=[
            ("APP-42", _BriefDraft(body="brief")),
            ("APP-42", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("Anderson's findings", _SpecSessionOutput(artifact_path=str(spec_path))),
            ("Anderson's findings", _SpecSessionOutput(artifact_path=str(spec_path))),
        ])
        from smith_acp.protocol import Finding
        anderson = FakeAndersonFactory()
        anderson.register_review(
            mode="spec",
            findings=ReviewFindings(mode="review", findings=[Finding(
                severity="high",  # pyright: ignore[reportArgumentType]
                confidence=90,
                location="docs/spec.md",
                description="unresolved",
            )]),
        )
        result = await smith_impl_run(
            input=_input(tmp_path),
            llm=llm,
            anderson_factory=anderson,
            claimer=FakeJiraClaimer(),
            pr_opener=FakePrOpener(),
            baseliner=FakeWorktreeBaseliner(),
        )
        assert result.result == "stuck"
        assert "spec" in (result.reason or "").lower()
```

- [ ] **Step 4: Run + commit**

```bash
uv run pytest tests/services/smith_impl/ -q
git add src/smith_acp/services/smith_impl/run.py tests/services/smith_impl/test_run.py
git commit -m "Phase 5.5 P5.5-T10: smith_impl_run drops skill_runner+reviser"
```

If smith_impl_run is re-exported from `services/__init__.py`, the import probably still works. If anything else broke (e.g., daemon-side callers), fix and include in the same commit.

---

### Task 11: Delete dead code + grep sweep

**Files:**
- Delete: `src/smith_acp/shared/skill_runner.py`
- Delete: `src/smith_acp/services/smith_impl/revise_artifact.py`
- Delete: `tests/shared/test_skill_runner.py`
- Delete: `tests/services/smith_impl/test_revise_artifact.py`
- Modify: any `__init__.py` re-exporting `SkillRunner` / `FakeSkillRunner` / `ReviseArtifactFn` / `FakeReviseArtifact`

- [ ] **Step 1: Verify nothing in src/ still imports the dead names**

Run: `grep -rn "SkillRunner\|FakeSkillRunner\|ReviseArtifactFn\|FakeReviseArtifact\|invoke_skill" src/ 2>&1`

You should see only the four files about to be deleted. If anything else matches (re-exports, stub imports), edit those first to drop the reference.

- [ ] **Step 2: Delete the files**

```bash
git rm src/smith_acp/shared/skill_runner.py src/smith_acp/services/smith_impl/revise_artifact.py tests/shared/test_skill_runner.py tests/services/smith_impl/test_revise_artifact.py
```

- [ ] **Step 3: Update `shared/__init__.py` if needed**

Run: `grep -n "SkillRunner\|FakeSkillRunner" src/smith_acp/shared/__init__.py`

If matches, remove those imports and `__all__` entries.

- [ ] **Step 4: Final grep — should return zero**

Run: `grep -rn "SkillRunner\|FakeSkillRunner\|ReviseArtifactFn\|FakeReviseArtifact\|invoke_skill" src/ tests/ 2>&1`

Expected: empty output.

- [ ] **Step 5: Run full suite + pyright + ruff**

Run: `uv run pytest -q && uv run pyright src/ tests/ 2>&1 | tail -3 && uv run ruff check src/ tests/`

Expected: all green.

- [ ] **Step 6: Commit**

```bash
git commit -m "Phase 5.5 P5.5-T11: delete SkillRunner + ReviseArtifactFn (per-step anti-patterns)"
```

---

### Task 12: Phase-level review

- [ ] **Step 1: Verify baseline is clean**

Run: `uv run pytest -q && uv run pyright src/ tests/ 2>&1 | tail -3 && uv run ruff check src/ tests/`

Expected: all green.

- [ ] **Step 2: Dispatch the phase-level review subagent**

Use the `feature-dev:code-reviewer` agent. Prompt template:

> Conduct a phase-level review of Phase 5.5 (smith-impl holistic redesign) at `/Users/lukas.rieger/StudioProjects/smith-agent-acp`.
>
> Phase 5.5 commits are the range from the first P5.5-T1 commit to HEAD. Run `git log --oneline | grep "Phase 5.5"` to see them.
>
> Plan: `docs/superpowers/plans/2026-05-13-phase-5_5-smith-impl-holistic-redesign.md`
> Spec: `docs/superpowers/specs/2026-05-13-phase-5_5-smith-impl-holistic-design.md`
>
> Verify:
> 1. Agent-freedom principle held — no system prompt restricts tools or plugins.
> 2. Round-cap + convergence rule + outcome accounting derive from code, not the agent.
> 3. The `confident` flag picks between the default and confident impl prompts; it never affects planning.
> 4. `run_agentic_session` is the only LLM entry point inside the gates (no `llm.call`).
> 5. `gate_with_anderson_loop` threads `prior_artifact` correctly (no closure-late-binding pitfall).
> 6. Test isolation guardrails hold; no real subprocess/network calls in tests.
> 7. Dead code is gone (grep for `SkillRunner|FakeSkillRunner|ReviseArtifactFn|FakeReviseArtifact|invoke_skill` returns zero in `src/` and `tests/`).
> 8. Pyright exhaustiveness on `gate_with_anderson_loop` and any `match` statements.
>
> Report findings prioritized high/medium/low. Cap under ~600 words.

- [ ] **Step 3: Apply review fixes**

If the review surfaces real issues (not mis-reads of the spec, not theoretical edge cases), fix them inline. Add tests. Commit as `Phase 5.5 P5.5-T12: review fixes (...)`.

- [ ] **Step 4: Update memory**

Update `/Users/lukas.rieger/.claude/projects/-Users-lukas-rieger/memory/project_smith_acp_phase_4_5_state.md` (or create a `project_smith_acp_phase_5_5_state.md` companion) to reflect Phase 5.5 completion. Mark next likely work as Phase 8c (smith-impl production wiring).

---

## Self-review

**Spec coverage.** Mapping each spec requirement to a task:

- "Three new gate-session modules" → T3 (spec), T4 (plan), T5 (impl) ✅
- "`enrich_brief` switches to `run_agentic_session`" → T1 ✅
- "Three gate orchestrators become thin wrappers around a reshaped `gate_with_anderson_loop`" → T6 (reshape) + T7/T8/T9 (rewire) ✅
- "`smith_impl_run` signature shrinks" → T10 ✅
- "`gate_impl` computes `git_range` ONCE before the loop" → T9 ✅
- "Delete SkillRunner + ReviseArtifactFn + their tests" → T11 ✅
- "Confident flag retained with corrected semantics" → T2 (two system prompts) + T5 (selection) + T9 (test that flag flows through) ✅
- "Each gate has its own pydantic output model" → T3/T4/T5 each define one ✅
- "`prior_artifact_path` threaded explicitly through SessionFn" → T6 ✅
- "Round-cap of 3 + convergence rule live in code" → T6 ✅
- "Phase-level review" → T12 ✅

**Placeholder scan.** No TBDs. Every step has the actual code or command. Test files include complete pydantic constructions.

**Type consistency.** `prior_findings: list[Finding] | None` and `prior_artifact: Path | None` match between SessionFn type alias (T6), all three session function signatures (T3/T4/T5), and all gate wrappers (T7/T8/T9). Output model names (`_SpecSessionOutput`, `_PlanSessionOutput`, `_ImplSessionOutput`) are consistent across session implementations and integration test.

**Potential rough edge:** `Finding.location` is assumed as the field name. T2 Step 2 includes an explicit verification step that catches a mismatch before the rest of the plan depends on it.

**Potential rough edge 2:** the `SpecReviewInput.artifact_path` placeholder on round 1 (before the agent has written anything) — addressed in T7 via the captured-list pattern; documented inline. Anderson's spec-mode is agentic post-4.5 so it reads the file via Read regardless; the field is now more of a hint than a strict path.
