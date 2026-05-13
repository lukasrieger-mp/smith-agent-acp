# Phase 8b — smith-fixer Production Wiring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Ship the production implementations of the three Protocol stubs that smith-fixer depends on — `FixApplier`, `GitPusher`, and a new `ThreadFetcher` — plus the `SummaryCommentPoster` and `ThreadResolver` needed for the converged-PR cleanup path. After Phase 8b, `smith_fixer_run` can be wired against real `gh` GraphQL, real `git push`, real `claude-agent-sdk`, and real `quality-check.sh`.

**Architecture:** Each production class lives next to its Protocol; tests in `tests/services/smith_fixer/` use `pytest-subprocess`'s `fp` fixture (for `gh`/`git`/`quality-check.sh`) and `pytest-mock`'s `mocker` fixture (for `claude_agent_sdk.query`). No test reaches any external service — the Phase 8a guards are the safety net if any wrapper accidentally tries.

The orchestrator (`smith_fixer_run`) is unchanged. We add new modules under `services/smith_fixer/` that implement the Protocols, and add tests that drive them.

---

## What's in Phase 8b vs deferred to Phase 8c+

**In Phase 8b (this plan):**
- `SubprocessFixApplier` — runs `claude-agent-sdk` to apply a code edit for one ReviewThread, then runs `quality-check.sh` via subprocess; reports outcome.
- `SubprocessGitPusher` — runs `git push origin <branch>` via subprocess; parses output for commit-count and reports outcome.
- `ThreadFetcher` Protocol + `GhThreadFetcher` — fetches unresolved review threads via `gh api graphql`; returns typed `ReviewThread` list. (No Protocol existed yet — smith_fixer_run currently takes `threads: Sequence[ReviewThread]` directly; Phase 8b introduces the fetcher behind a Protocol so production wiring of the daemon can call it.)
- `ThreadResolver` Protocol + `GhThreadResolver` — calls `gh api graphql` resolveReviewThread mutation; idempotent.
- `SummaryCommentPoster` Protocol + `GhSummaryCommentPoster` — calls `gh pr comment` to post the convergence summary.

**Deferred to Phase 8c+:**
- smith-impl production wiring (JiraClaimer, PrOpener, WorktreeBaseliner, ReviseArtifactFn, SkillRunner) — Phase 8c
- Poller production wiring (JiraCandidateFetcher, PrCommentsFetcher, StopFileWatcher) — Phase 8d
- Daemon-side wiring (spawn pollers, consume queue) — Phase 8d/8e
- Daemon process model (fork/signal/UDS subprocess transport) — Phase 8e

The Phase 8b deliverable: the four production classes above, each backed by `pytest-subprocess`-mocked tests; no integration of these classes into the actual daemon yet (that's Phase 8e).

---

## File structure

| File | Responsibility |
|---|---|
| `src/smith_acp/services/smith_fixer/thread_fetcher.py` | `ThreadFetcher` Protocol + `FakeThreadFetcher` + `GhThreadFetcher` |
| `src/smith_acp/services/smith_fixer/thread_resolver.py` | `ThreadResolver` Protocol + `FakeThreadResolver` + `GhThreadResolver` |
| `src/smith_acp/services/smith_fixer/summary_comment_poster.py` | `SummaryCommentPoster` Protocol + `FakeSummaryCommentPoster` + `GhSummaryCommentPoster` |
| `src/smith_acp/services/smith_fixer/subprocess_fix_applier.py` | `SubprocessFixApplier` — claude-agent-sdk + quality-check.sh |
| `src/smith_acp/services/smith_fixer/subprocess_git_pusher.py` | `SubprocessGitPusher` — git push via subprocess |

Plus tests under `tests/services/smith_fixer/` and a Phase 8b integration test that wires `smith_fixer_run` end-to-end against the production classes (with `fp` + `mocker`).

---

## Design notes

### Why ThreadFetcher / ThreadResolver / SummaryCommentPoster are new

In Phase 4 the smith-fixer orchestrator took `threads: Sequence[ReviewThread]` as an input parameter — production wiring of "fetch the threads" was deferred. Same for "resolve a dismissed thread" and "post the convergence summary." Phase 8b introduces all three behind Protocols so the daemon can wire them in Phase 8e without the orchestrator changing shape.

The orchestrator itself does NOT need modification for Phase 8b. The `smith_fixer_run` signature stays as is; the daemon-side wiring (Phase 8e) will compose these Protocols around `smith_fixer_run`.

### gh GraphQL request shape

`gh api graphql -f query='...' -F prNumber=891 -F owner=myorg -F repo=foo` returns JSON on stdout. We parse with pydantic models. The query for unresolved threads:

```graphql
query($owner: String!, $repo: String!, $pr: Int!) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $pr) {
      reviewThreads(first: 100) {
        nodes {
          id
          isResolved
          path
          line
          comments(first: 1) {
            nodes { author { login } body }
          }
        }
      }
    }
  }
}
```

We filter `isResolved=false` client-side and map each thread to `ReviewThread(thread_id=node.id, path, line, body=first_comment.body, author=first_comment.author.login)`.

Owner+repo are derived from the PR's git remote (we'd call `gh repo view --json owner,name` in production, but for the typed Protocol we'll require the caller to pass `owner: str, repo: str` and let Phase 8e plumb it from the WatchdogConfig + remote inspection).

### quality-check.sh contract

`quality-check.sh` is the standard convention in target repos. It runs in the worktree, exits 0 on pass, non-zero on fail. We capture stdout+stderr for the error_message.

### git push idempotency

`git push origin <branch>` from a worktree: success path returns `Everything up-to-date` (no new commits) or counts pushed commits from stderr. We parse `git push --porcelain` output for deterministic parsing.

### Test pattern

Each production class gets:
1. A small Protocol-conformance test (`isinstance` check)
2. A "happy path" test using `fp` to register the expected subprocess calls + canned outputs
3. A "failure" test (non-zero exit, malformed output) confirming error_message bubbles up
4. An "asserts argv shape" test confirming we call gh/git correctly

`claude_agent_sdk.query` is patched via `mocker.patch.object(claude_agent_sdk, "query", side_effect=fake_query)` in `SubprocessFixApplier` tests.

---

### Task 1: ThreadFetcher Protocol + Fake + GhThreadFetcher

- [ ] **Files**:
  - Create: `src/smith_acp/services/smith_fixer/thread_fetcher.py`
  - Create: `tests/services/smith_fixer/test_thread_fetcher.py`

- [ ] **Source**:

```python
"""ThreadFetcher — fetch unresolved review threads for a PR.

Production: wraps `gh api graphql` to query the PR's review threads,
filters unresolved, and maps to typed ReviewThread instances. Tests
inject FakeThreadFetcher with pre-registered thread lists per PR.
"""
from __future__ import annotations

import json
import subprocess
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict

from smith_acp.services.smith_fixer.review_thread import ReviewThread


class ThreadFetcher(Protocol):
    """Fetch unresolved review threads on one PR."""

    async def fetch(
        self, *, owner: str, repo: str, pr_number: int,
    ) -> list[ReviewThread]: ...


class FakeThreadFetcher:
    """Test double. Pre-register thread lists per pr_number."""

    def __init__(self) -> None:
        self._threads: dict[int, list[ReviewThread]] = {}
        self.calls: list[tuple[str, str, int]] = []

    def register(self, *, pr_number: int, threads: list[ReviewThread]) -> None:
        self._threads[pr_number] = list(threads)

    async def fetch(
        self, *, owner: str, repo: str, pr_number: int,
    ) -> list[ReviewThread]:
        self.calls.append((owner, repo, pr_number))
        return list(self._threads.get(pr_number, []))


_GH_GRAPHQL_QUERY = """
query($owner: String!, $repo: String!, $pr: Int!) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $pr) {
      reviewThreads(first: 100) {
        nodes {
          id
          isResolved
          path
          line
          comments(first: 1) {
            nodes { author { login } body }
          }
        }
      }
    }
  }
}
""".strip()


class _RawComment(BaseModel):
    model_config = ConfigDict(extra="ignore")
    author: dict[str, Any]
    body: str


class _RawCommentsConnection(BaseModel):
    model_config = ConfigDict(extra="ignore")
    nodes: list[_RawComment]


class _RawThread(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    isResolved: bool  # noqa: N815
    path: str
    line: int | None = None
    comments: _RawCommentsConnection


class _RawThreadsConnection(BaseModel):
    model_config = ConfigDict(extra="ignore")
    nodes: list[_RawThread]


class _RawPullRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    reviewThreads: _RawThreadsConnection  # noqa: N815


class _RawRepository(BaseModel):
    model_config = ConfigDict(extra="ignore")
    pullRequest: _RawPullRequest  # noqa: N815


class _RawData(BaseModel):
    model_config = ConfigDict(extra="ignore")
    repository: _RawRepository


class _RawResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    data: _RawData


class GhThreadFetcher:
    """Production ThreadFetcher — shells out to `gh api graphql`."""

    async def fetch(
        self, *, owner: str, repo: str, pr_number: int,
    ) -> list[ReviewThread]:
        result = subprocess.run(  # noqa: S603 — argv is fixed, no shell
            [
                "gh", "api", "graphql",
                "-f", f"query={_GH_GRAPHQL_QUERY}",
                "-F", f"owner={owner}",
                "-F", f"repo={repo}",
                "-F", f"pr={pr_number}",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"gh api graphql failed (exit {result.returncode}): {result.stderr}"
            )
        parsed = _RawResponse.model_validate_json(result.stdout)
        out: list[ReviewThread] = []
        for raw in parsed.data.repository.pullRequest.reviewThreads.nodes:
            if raw.isResolved:
                continue
            if not raw.comments.nodes:
                continue
            first = raw.comments.nodes[0]
            author = str(first.author.get("login", "unknown"))
            out.append(ReviewThread(
                thread_id=raw.id,
                path=raw.path,
                line=raw.line,
                body=first.body,
                author=author,
            ))
        return out
```

- [ ] **Test**:

```python
"""Tests for ThreadFetcher + FakeThreadFetcher + GhThreadFetcher."""
from __future__ import annotations

import json

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.services.smith_fixer.thread_fetcher import (
    FakeThreadFetcher,
    GhThreadFetcher,
    ThreadFetcher,
)


class TestFakeThreadFetcher:
    @pytest.mark.asyncio
    async def test_returns_canned(self) -> None:
        f = FakeThreadFetcher()
        f.register(pr_number=891, threads=[
            ReviewThread(thread_id="t1", path="x.py", line=1, body="b", author="a"),
        ])
        result = await f.fetch(owner="o", repo="r", pr_number=891)
        assert len(result) == 1
        assert result[0].thread_id == "t1"
        assert f.calls == [("o", "r", 891)]

    @pytest.mark.asyncio
    async def test_default_empty(self) -> None:
        f = FakeThreadFetcher()
        result = await f.fetch(owner="o", repo="r", pr_number=1)
        assert result == []

    def test_protocol_check(self) -> None:
        t: ThreadFetcher = FakeThreadFetcher()
        assert t is not None


def _graphql_response(threads: list[dict]) -> bytes:
    return json.dumps({
        "data": {
            "repository": {
                "pullRequest": {
                    "reviewThreads": {"nodes": threads},
                },
            },
        },
    }).encode()


class TestGhThreadFetcher:
    @pytest.mark.asyncio
    async def test_parses_unresolved_threads(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "api", "graphql", fp.any()],
            stdout=_graphql_response([
                {
                    "id": "PRRT_1",
                    "isResolved": False,
                    "path": "src/foo.kt",
                    "line": 42,
                    "comments": {
                        "nodes": [{
                            "author": {"login": "alice"},
                            "body": "fix this",
                        }],
                    },
                },
                {
                    "id": "PRRT_2",
                    "isResolved": True,  # filtered out
                    "path": "src/bar.kt",
                    "line": 1,
                    "comments": {
                        "nodes": [{
                            "author": {"login": "bob"},
                            "body": "resolved",
                        }],
                    },
                },
            ]),
            returncode=0,
        )

        f = GhThreadFetcher()
        result = await f.fetch(owner="myorg", repo="repo", pr_number=891)
        assert len(result) == 1
        assert result[0].thread_id == "PRRT_1"
        assert result[0].path == "src/foo.kt"
        assert result[0].author == "alice"

    @pytest.mark.asyncio
    async def test_skips_thread_with_no_comments(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "api", "graphql", fp.any()],
            stdout=_graphql_response([
                {
                    "id": "PRRT_x",
                    "isResolved": False,
                    "path": "x.kt",
                    "line": 1,
                    "comments": {"nodes": []},
                },
            ]),
        )
        result = await GhThreadFetcher().fetch(owner="o", repo="r", pr_number=1)
        assert result == []

    @pytest.mark.asyncio
    async def test_gh_failure_raises(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "api", "graphql", fp.any()],
            stdout=b"", stderr=b"auth required", returncode=1,
        )
        with pytest.raises(RuntimeError, match="gh api graphql failed"):
            await GhThreadFetcher().fetch(owner="o", repo="r", pr_number=1)

    def test_protocol_check(self) -> None:
        t: ThreadFetcher = GhThreadFetcher()
        assert t is not None
```

- [ ] **Verify + commit** with subject "Phase 8b P8b-T1: ThreadFetcher Protocol + GhThreadFetcher".

---

### Task 2: ThreadResolver Protocol + Fake + GhThreadResolver

- [ ] **Files**:
  - Create: `src/smith_acp/services/smith_fixer/thread_resolver.py`
  - Create: `tests/services/smith_fixer/test_thread_resolver.py`

- [ ] **Source**:

```python
"""ThreadResolver — marks a review thread as resolved on GitHub.

Production: wraps `gh api graphql` resolveReviewThread mutation.
Idempotent — already-resolved threads succeed silently.
"""
from __future__ import annotations

import subprocess
from typing import Protocol


_GH_RESOLVE_MUTATION = """
mutation($threadId: ID!) {
  resolveReviewThread(input: {threadId: $threadId}) {
    thread { id isResolved }
  }
}
""".strip()


class ThreadResolver(Protocol):
    """Mark one review thread as resolved."""

    async def resolve(self, *, thread_id: str) -> None: ...


class FakeThreadResolver:
    """Test double — records resolved thread_ids."""

    def __init__(self) -> None:
        self.resolved: list[str] = []
        self._fail_next: str | None = None

    def fail_next(self, error_message: str) -> None:
        self._fail_next = error_message

    async def resolve(self, *, thread_id: str) -> None:
        if self._fail_next is not None:
            msg = self._fail_next
            self._fail_next = None
            raise RuntimeError(msg)
        self.resolved.append(thread_id)


class GhThreadResolver:
    """Production ThreadResolver — shells out to `gh api graphql`."""

    async def resolve(self, *, thread_id: str) -> None:
        result = subprocess.run(  # noqa: S603
            [
                "gh", "api", "graphql",
                "-f", f"query={_GH_RESOLVE_MUTATION}",
                "-F", f"threadId={thread_id}",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"gh api graphql resolveReviewThread failed "
                f"(exit {result.returncode}): {result.stderr}"
            )
```

- [ ] **Test**:

```python
"""Tests for ThreadResolver."""
from __future__ import annotations

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_fixer.thread_resolver import (
    FakeThreadResolver,
    GhThreadResolver,
    ThreadResolver,
)


class TestFakeThreadResolver:
    @pytest.mark.asyncio
    async def test_records_resolve(self) -> None:
        r = FakeThreadResolver()
        await r.resolve(thread_id="t1")
        await r.resolve(thread_id="t2")
        assert r.resolved == ["t1", "t2"]

    @pytest.mark.asyncio
    async def test_fail_next(self) -> None:
        r = FakeThreadResolver()
        r.fail_next("nope")
        with pytest.raises(RuntimeError, match="nope"):
            await r.resolve(thread_id="t1")

    def test_protocol_check(self) -> None:
        r: ThreadResolver = FakeThreadResolver()
        assert r is not None


class TestGhThreadResolver:
    @pytest.mark.asyncio
    async def test_success(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "api", "graphql", fp.any()],
            stdout=b"{}", returncode=0,
        )
        await GhThreadResolver().resolve(thread_id="PRRT_1")

    @pytest.mark.asyncio
    async def test_failure_raises(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "api", "graphql", fp.any()],
            stdout=b"", stderr=b"thread not found", returncode=1,
        )
        with pytest.raises(RuntimeError, match="resolveReviewThread failed"):
            await GhThreadResolver().resolve(thread_id="PRRT_1")

    def test_protocol_check(self) -> None:
        r: ThreadResolver = GhThreadResolver()
        assert r is not None
```

- [ ] **Verify + commit** with subject "Phase 8b P8b-T2: ThreadResolver Protocol + GhThreadResolver".

---

### Task 3: SummaryCommentPoster Protocol + Fake + GhSummaryCommentPoster

- [ ] **Files**:
  - Create: `src/smith_acp/services/smith_fixer/summary_comment_poster.py`
  - Create: `tests/services/smith_fixer/test_summary_comment_poster.py`

- [ ] **Source**:

```python
"""SummaryCommentPoster — posts a convergence summary comment on a PR.

Production: wraps `gh pr comment`. Tests use FakeSummaryCommentPoster.
"""
from __future__ import annotations

import subprocess
from typing import Protocol


class SummaryCommentPoster(Protocol):
    """Post one comment on a PR."""

    async def post(self, *, pr_number: int, body: str) -> None: ...


class FakeSummaryCommentPoster:
    """Test double — records posted comments per pr_number."""

    def __init__(self) -> None:
        self.posts: list[tuple[int, str]] = []
        self._fail_next: str | None = None

    def fail_next(self, error_message: str) -> None:
        self._fail_next = error_message

    async def post(self, *, pr_number: int, body: str) -> None:
        if self._fail_next is not None:
            msg = self._fail_next
            self._fail_next = None
            raise RuntimeError(msg)
        self.posts.append((pr_number, body))


class GhSummaryCommentPoster:
    """Production SummaryCommentPoster — shells out to `gh pr comment`."""

    async def post(self, *, pr_number: int, body: str) -> None:
        result = subprocess.run(  # noqa: S603
            ["gh", "pr", "comment", str(pr_number), "--body", body],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"gh pr comment failed (exit {result.returncode}): {result.stderr}"
            )
```

- [ ] **Test**:

```python
"""Tests for SummaryCommentPoster."""
from __future__ import annotations

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_fixer.summary_comment_poster import (
    FakeSummaryCommentPoster,
    GhSummaryCommentPoster,
    SummaryCommentPoster,
)


class TestFakeSummaryCommentPoster:
    @pytest.mark.asyncio
    async def test_records_post(self) -> None:
        p = FakeSummaryCommentPoster()
        await p.post(pr_number=891, body="converged")
        assert p.posts == [(891, "converged")]

    @pytest.mark.asyncio
    async def test_fail_next(self) -> None:
        p = FakeSummaryCommentPoster()
        p.fail_next("nope")
        with pytest.raises(RuntimeError, match="nope"):
            await p.post(pr_number=1, body="x")

    def test_protocol_check(self) -> None:
        p: SummaryCommentPoster = FakeSummaryCommentPoster()
        assert p is not None


class TestGhSummaryCommentPoster:
    @pytest.mark.asyncio
    async def test_success(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "pr", "comment", "891", "--body", fp.any()],
            stdout=b"https://github.com/x/y/pull/891#issuecomment-1\n",
            returncode=0,
        )
        await GhSummaryCommentPoster().post(pr_number=891, body="converged after 3 rounds")

    @pytest.mark.asyncio
    async def test_failure_raises(self, fp: FakeProcess) -> None:
        fp.register(
            ["gh", "pr", "comment", fp.any()],
            stdout=b"", stderr=b"auth required", returncode=1,
        )
        with pytest.raises(RuntimeError, match="gh pr comment failed"):
            await GhSummaryCommentPoster().post(pr_number=1, body="x")

    def test_protocol_check(self) -> None:
        p: SummaryCommentPoster = GhSummaryCommentPoster()
        assert p is not None
```

- [ ] **Verify + commit** with subject "Phase 8b P8b-T3: SummaryCommentPoster Protocol + GhSummaryCommentPoster".

---

### Task 4: SubprocessGitPusher

- [ ] **Files**:
  - Create: `src/smith_acp/services/smith_fixer/subprocess_git_pusher.py`
  - Create: `tests/services/smith_fixer/test_subprocess_git_pusher.py`

- [ ] **Source**:

```python
"""SubprocessGitPusher — production GitPusher backed by `git push`."""
from __future__ import annotations

import asyncio
from pathlib import Path

from smith_acp.services.smith_fixer.git_pusher import GitPusher, PushOutcome


class SubprocessGitPusher:
    """Production GitPusher — shells out to `git push origin <branch>`.

    Uses --porcelain output for deterministic parsing.
    """

    async def push(self, *, worktree: Path, branch: str) -> PushOutcome:
        proc = await asyncio.create_subprocess_exec(
            "git", "push", "--porcelain", "origin", branch,
            cwd=str(worktree),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_bytes, stderr_bytes = await proc.communicate()
        stdout = stdout_bytes.decode("utf-8", errors="replace")
        stderr = stderr_bytes.decode("utf-8", errors="replace")
        if proc.returncode != 0:
            return PushOutcome(
                success=False,
                error_message=(stderr or stdout).strip(),
            )
        # --porcelain lines start with one of:
        #   '=' = up-to-date (no new commits)
        #   '*' = new branch
        #   ' ' = fast-forward (new commits)
        #   '+' = forced update
        # We treat any non-'=' line as commits pushed; line count is the
        # count of refspecs, not commits, but for our purposes (smith-fixer
        # pushes one branch per round) it's a "did we push anything" signal.
        commits_pushed = sum(
            1 for line in stdout.splitlines()
            if line and not line.startswith("=") and not line.startswith("Done")
        )
        return PushOutcome(success=True, commits_pushed=commits_pushed)


# Re-export typed Protocol satisfaction
_PROTOCOL_CHECK: GitPusher = SubprocessGitPusher()
```

Note: the `_PROTOCOL_CHECK` line at module level is a static-assertion trick that pyright checks at import time — it forces a compile-time error if `SubprocessGitPusher` ever drifts from the `GitPusher` Protocol. If preferred, this can be moved into a `test_protocol_check` runtime test.

Actually, the bottom line causes a module-load side effect. Better to remove it and let the test_protocol_check in the test file do the verification:

```python
"""SubprocessGitPusher — production GitPusher backed by `git push`."""
from __future__ import annotations

import asyncio
from pathlib import Path

from smith_acp.services.smith_fixer.git_pusher import PushOutcome


class SubprocessGitPusher:
    """Production GitPusher — shells out to `git push origin <branch>`.

    Uses --porcelain output for deterministic parsing.
    """

    async def push(self, *, worktree: Path, branch: str) -> PushOutcome:
        proc = await asyncio.create_subprocess_exec(
            "git", "push", "--porcelain", "origin", branch,
            cwd=str(worktree),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_bytes, stderr_bytes = await proc.communicate()
        stdout = stdout_bytes.decode("utf-8", errors="replace")
        stderr = stderr_bytes.decode("utf-8", errors="replace")
        if proc.returncode != 0:
            return PushOutcome(
                success=False,
                error_message=(stderr or stdout).strip(),
            )
        commits_pushed = sum(
            1 for line in stdout.splitlines()
            if line and not line.startswith("=") and not line.startswith("Done")
        )
        return PushOutcome(success=True, commits_pushed=commits_pushed)
```

- [ ] **Test**:

```python
"""Tests for SubprocessGitPusher."""
from __future__ import annotations

from pathlib import Path

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_fixer.git_pusher import GitPusher
from smith_acp.services.smith_fixer.subprocess_git_pusher import SubprocessGitPusher


class TestSubprocessGitPusher:
    @pytest.mark.asyncio
    async def test_success_with_commits(self, fp: FakeProcess, tmp_path: Path) -> None:
        fp.register(
            ["git", "push", "--porcelain", "origin", "task/x"],
            stdout=b"=\trefs/heads/task/x:refs/heads/task/x\t[up to date]\n"
                   b"*\trefs/heads/new:refs/heads/new\t[new branch]\n"
                   b"Done\n",
            returncode=0,
        )
        result = await SubprocessGitPusher().push(worktree=tmp_path, branch="task/x")
        assert result.success is True
        assert result.commits_pushed == 1   # one '*' line, '=' and 'Done' excluded

    @pytest.mark.asyncio
    async def test_up_to_date(self, fp: FakeProcess, tmp_path: Path) -> None:
        fp.register(
            ["git", "push", "--porcelain", "origin", "task/x"],
            stdout=b"=\trefs/heads/task/x:refs/heads/task/x\t[up to date]\nDone\n",
            returncode=0,
        )
        result = await SubprocessGitPusher().push(worktree=tmp_path, branch="task/x")
        assert result.success is True
        assert result.commits_pushed == 0

    @pytest.mark.asyncio
    async def test_failure(self, fp: FakeProcess, tmp_path: Path) -> None:
        fp.register(
            ["git", "push", "--porcelain", "origin", "task/x"],
            stdout=b"", stderr=b"fatal: remote rejected\n",
            returncode=1,
        )
        result = await SubprocessGitPusher().push(worktree=tmp_path, branch="task/x")
        assert result.success is False
        assert "remote rejected" in (result.error_message or "")

    def test_protocol_check(self) -> None:
        p: GitPusher = SubprocessGitPusher()
        assert p is not None
```

- [ ] **Verify + commit** with subject "Phase 8b P8b-T4: SubprocessGitPusher".

---

### Task 5: SubprocessFixApplier

This is the largest. The applier:
1. Calls `claude_agent_sdk.query` with a prompt that includes the finding + path + line, asking Claude to apply an edit. (Claude has Edit/Write tools enabled to perform the edit.)
2. Runs `quality-check.sh` in the worktree via subprocess. Non-zero exit = quality check failed.
3. Returns `FixOutcome(success, quality_check_passed, error_message)`.

Tests use `mocker.patch.object(claude_agent_sdk, "query", side_effect=...)` for the SDK and `fp` for `quality-check.sh`.

- [ ] **Files**:
  - Create: `src/smith_acp/services/smith_fixer/subprocess_fix_applier.py`
  - Create: `tests/services/smith_fixer/test_subprocess_fix_applier.py`

- [ ] **Source**:

```python
"""SubprocessFixApplier — production FixApplier.

Uses claude_agent_sdk.query (with Edit/Write tools enabled) to apply
the code edit for one ReviewThread, then runs quality-check.sh in the
worktree to validate.
"""
from __future__ import annotations

import subprocess
from collections.abc import AsyncIterator
from pathlib import Path

import claude_agent_sdk
from claude_agent_sdk import ClaudeAgentOptions

from smith_acp.services.smith_fixer.fix_applier import FixOutcome
from smith_acp.services.smith_fixer.review_thread import ReviewThread


_FIX_SYSTEM_PROMPT = (
    "You are Smith, applying one PR review finding. "
    "Read the existing code at the indicated path and line, then make "
    "the smallest edit that addresses the reviewer's concern. Use the "
    "Edit tool. Do not modify unrelated code. After the edit, output "
    "a one-line summary of what you changed."
)


class SubprocessFixApplier:
    """Production FixApplier — claude-agent-sdk + quality-check.sh.

    Constructed once per worker run. The model and quality-check path
    are configurable; defaults match the smith-acp production conventions.
    """

    def __init__(
        self,
        *,
        model: str = "claude-opus-4-7",
        quality_check_path: str = "./quality-check.sh",
    ) -> None:
        self._model = model
        self._quality_check_path = quality_check_path

    async def apply(
        self,
        *,
        thread: ReviewThread,
        worktree: Path,
    ) -> FixOutcome:
        # 1. Have Claude apply the edit
        line_suffix = f":{thread.line}" if thread.line else ""
        user_prompt = (
            f"Apply the following review finding from {thread.author}:\n\n"
            f"File: {thread.path}{line_suffix}\n"
            f"Comment: {thread.body}\n\n"
            "Make the minimal edit. Use the Edit tool."
        )
        options = ClaudeAgentOptions(
            system_prompt=_FIX_SYSTEM_PROMPT,
            model=self._model,
            tools=["Read", "Edit", "Write", "Grep"],
            cwd=str(worktree),
        )
        try:
            async for _msg in claude_agent_sdk.query(prompt=user_prompt, options=options):
                pass
        except Exception as e:  # noqa: BLE001
            return FixOutcome(
                success=False,
                quality_check_passed=False,
                error_message=f"claude-agent-sdk query failed: {e}",
            )

        # 2. Run quality check
        result = subprocess.run(  # noqa: S603
            [self._quality_check_path],
            cwd=str(worktree),
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            return FixOutcome(
                success=False,
                quality_check_passed=False,
                error_message=(
                    f"quality-check.sh failed (exit {result.returncode}): "
                    f"{(result.stderr or result.stdout).strip()[:500]}"
                ),
            )

        return FixOutcome(success=True, quality_check_passed=True)
```

- [ ] **Test**:

```python
"""Tests for SubprocessFixApplier."""
from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from pytest_mock import MockerFixture
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.services.smith_fixer.fix_applier import FixApplier
from smith_acp.services.smith_fixer.review_thread import ReviewThread
from smith_acp.services.smith_fixer.subprocess_fix_applier import SubprocessFixApplier


def _thread() -> ReviewThread:
    return ReviewThread(
        thread_id="t1",
        path="src/foo.py",
        line=42,
        body="add a null check",
        author="alice",
    )


async def _empty_query(*, prompt: str, options: object) -> AsyncIterator[object]:
    """Stand-in claude_agent_sdk.query that yields nothing (Claude made the edit silently)."""
    del prompt, options
    return
    yield  # unreachable, makes this an async generator


class TestSubprocessFixApplier:
    @pytest.mark.asyncio
    async def test_success_path(
        self, mocker: MockerFixture, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        import claude_agent_sdk
        mocker.patch.object(claude_agent_sdk, "query", side_effect=_empty_query)
        fp.register([fp.any()], stdout=b"checks ok\n", returncode=0)

        result = await SubprocessFixApplier().apply(thread=_thread(), worktree=tmp_path)
        assert result.success is True
        assert result.quality_check_passed is True

    @pytest.mark.asyncio
    async def test_quality_check_fails(
        self, mocker: MockerFixture, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        import claude_agent_sdk
        mocker.patch.object(claude_agent_sdk, "query", side_effect=_empty_query)
        fp.register([fp.any()], stdout=b"", stderr=b"lint errors\n", returncode=1)

        result = await SubprocessFixApplier().apply(thread=_thread(), worktree=tmp_path)
        assert result.success is False
        assert result.quality_check_passed is False
        assert "lint errors" in (result.error_message or "")

    @pytest.mark.asyncio
    async def test_sdk_error_returns_failure(
        self, mocker: MockerFixture, tmp_path: Path,
    ) -> None:
        import claude_agent_sdk

        async def _boom(*, prompt: str, options: object) -> AsyncIterator[object]:
            del prompt, options
            raise RuntimeError("boom")
            yield  # unreachable

        mocker.patch.object(claude_agent_sdk, "query", side_effect=_boom)

        result = await SubprocessFixApplier().apply(thread=_thread(), worktree=tmp_path)
        assert result.success is False
        assert "claude-agent-sdk query failed" in (result.error_message or "")

    def test_protocol_check(self) -> None:
        a: FixApplier = SubprocessFixApplier()
        assert a is not None
```

Note: the `_empty_query` async generator pattern (with `return; yield`) is a Python idiom to declare an async generator that yields nothing. If pyright objects, alternative is `if False: yield`. Verify which one pyright accepts.

- [ ] **Verify + commit** with subject "Phase 8b P8b-T5: SubprocessFixApplier".

---

### Task 6: Phase-level review

After T1-T5 land:

- [ ] Run `uv run pytest -q` — expect 380 + ~25 new ≈ 405, all green.
- [ ] Run `uv run pyright src/ tests/` — clean (0 errors; warnings from library deps acceptable).
- [ ] Run `uv run ruff check src/ tests/` — clean.
- [ ] Dispatch phase-level review subagent: verify each T1-T5 production class has Protocol-conformance + happy-path + failure-path + argv-shape tests; verify no test reaches a real external service; verify pytest-subprocess `fp` and pytest-mock `mocker` are used consistently.

---

## Self-review

**Spec coverage**: Phase 8b ships the five production classes smith-fixer needs in the production path: ThreadFetcher (gh GraphQL), ThreadResolver (gh GraphQL mutation), SummaryCommentPoster (gh pr comment), SubprocessGitPusher (git push), SubprocessFixApplier (claude-agent-sdk + quality-check.sh). Daemon-side composition of these is deferred to Phase 8e.

**Test isolation**: every test uses `fp` (pytest-subprocess) or `mocker` (pytest-mock) — never real binaries, never real claude-agent-sdk. The Phase 8a autouse guard is the safety net if any test forgets.

**Type discipline**: pydantic models for every GraphQL response shape; Protocol-conformance test for each production class.

**Naming**: production classes are prefixed `Gh*` (for gh-backed) or `Subprocess*` (for direct subprocess). Phase 8c (smith-impl) follows the same convention.

**No premature features**: no retries, no caching, no concurrent batching. Each wrapper is one subprocess call. Retries belong at the daemon level (Phase 8e).
