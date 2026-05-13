"""Tests for smith-fixer handler (orchestration + URL parsing)."""
from __future__ import annotations

from pathlib import Path

import pytest
from pytest_subprocess.fake_process import FakeProcess

from smith_acp.protocol import FixerOutcome, FixPrRoundInput
from smith_acp.services.smith_fixer.git_pusher import FakeGitPusher
from smith_acp.services.smith_fixer.thread_fetcher import FakeThreadFetcher
from smith_acp.shared import FakeLlmClient
from smith_acp.shared.anderson_factory import FakeAndersonFactory
from smith_acp.worker.deps import SmithFixerDeps
from smith_acp.worker.handlers.smith_fixer import (
    parse_github_origin,
    run_smith_fixer,
)


class TestParseGithubOrigin:
    def test_https_url(self) -> None:
        assert parse_github_origin("https://github.com/myorg/myrepo.git") == ("myorg", "myrepo")

    def test_https_url_no_dot_git(self) -> None:
        assert parse_github_origin("https://github.com/myorg/myrepo") == ("myorg", "myrepo")

    def test_ssh_url(self) -> None:
        assert parse_github_origin("git@github.com:myorg/myrepo.git") == ("myorg", "myrepo")

    def test_ssh_url_no_dot_git(self) -> None:
        assert parse_github_origin("git@github.com:myorg/myrepo") == ("myorg", "myrepo")

    def test_https_with_trailing_slash(self) -> None:
        assert parse_github_origin("https://github.com/myorg/myrepo/") == ("myorg", "myrepo")

    def test_non_github_url_raises(self) -> None:
        with pytest.raises(ValueError, match="not a GitHub remote URL"):
            parse_github_origin("https://gitlab.com/x/y.git")


def _input(tmp_path: Path) -> FixPrRoundInput:
    target = tmp_path / "repo"
    target.mkdir()
    wt = tmp_path / "wt"
    wt.mkdir()
    return FixPrRoundInput(
        pr_number=891,
        branch="task/x",
        target_repo=target,
        worktree=wt,
    )


def _fake_deps(llm: FakeLlmClient, fetcher: FakeThreadFetcher) -> SmithFixerDeps:
    return SmithFixerDeps(
        llm=llm,
        anderson_factory=FakeAndersonFactory(),
        pusher=FakeGitPusher(),
        fetcher=fetcher,
    )


class TestRunSmithFixer:
    @pytest.mark.asyncio
    async def test_no_threads_returns_degenerate(
        self, fp: FakeProcess, tmp_path: Path,
    ) -> None:
        input = _input(tmp_path)
        fp.register(
            ["git", "remote", "get-url", "origin"],
            stdout="https://github.com/myorg/myrepo.git\n",
            returncode=0,
        )
        fetcher = FakeThreadFetcher()
        result = await run_smith_fixer(
            input=input, deps=_fake_deps(FakeLlmClient(), fetcher),
        )
        assert isinstance(result, FixerOutcome)
        assert result.result == "degenerate"
        assert fetcher.calls == [("myorg", "myrepo", 891)]
