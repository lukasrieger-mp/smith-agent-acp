"""Production-deps construction tests. Catches fake-leak into production."""
from __future__ import annotations

from pathlib import Path

from smith_acp.services.smith_fixer.subprocess_git_pusher import SubprocessGitPusher
from smith_acp.services.smith_fixer.thread_fetcher import GhThreadFetcher
from smith_acp.services.smith_impl.jira_claimer import AcliJiraClaimer
from smith_acp.services.smith_impl.pr_opener import SubprocessPrOpener
from smith_acp.services.smith_impl.worktree_baseliner import SubprocessWorktreeBaseliner
from smith_acp.shared.anthropic_llm_client import AnthropicLlmClient
from smith_acp.state import WatchdogConfig
from smith_acp.worker.deps import (
    build_anderson_deps,
    build_smith_fixer_deps,
    build_smith_impl_deps,
)
from smith_acp.worker.local_anderson_factory import LocalAndersonFactory


def _config(tmp_path: Path) -> WatchdogConfig:
    return WatchdogConfig(target_repo=tmp_path, jira_project_key="APP")


class TestBuildSmithImplDeps:
    def test_constructs_production_classes(self, tmp_path: Path) -> None:
        deps = build_smith_impl_deps(_config(tmp_path))
        assert isinstance(deps.llm, AnthropicLlmClient)
        assert isinstance(deps.anderson_factory, LocalAndersonFactory)
        assert isinstance(deps.claimer, AcliJiraClaimer)
        assert isinstance(deps.pr_opener, SubprocessPrOpener)
        assert isinstance(deps.baseliner, SubprocessWorktreeBaseliner)


class TestBuildSmithFixerDeps:
    def test_constructs_production_classes(self, tmp_path: Path) -> None:
        deps = build_smith_fixer_deps(_config(tmp_path))
        assert isinstance(deps.llm, AnthropicLlmClient)
        assert isinstance(deps.anderson_factory, LocalAndersonFactory)
        assert isinstance(deps.pusher, SubprocessGitPusher)
        assert isinstance(deps.fetcher, GhThreadFetcher)


class TestBuildAndersonDeps:
    def test_constructs_production_classes(self, tmp_path: Path) -> None:
        deps = build_anderson_deps(_config(tmp_path))
        assert isinstance(deps.llm, AnthropicLlmClient)
