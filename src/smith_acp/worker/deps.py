"""Production deps construction for each worker role.

Three free functions build the deps for one worker process. Each
function reads only WatchdogConfig (no env vars, no global state).

Deps are frozen dataclasses (not pydantic) because Protocol-typed
fields aren't valid for pydantic's runtime isinstance validation.
"""
from __future__ import annotations

from dataclasses import dataclass

from smith_acp.services.smith_fixer.git_pusher import GitPusher
from smith_acp.services.smith_fixer.subprocess_git_pusher import SubprocessGitPusher
from smith_acp.services.smith_fixer.thread_fetcher import GhThreadFetcher, ThreadFetcher
from smith_acp.services.smith_impl.jira_claimer import AcliJiraClaimer, JiraClaimer
from smith_acp.services.smith_impl.pr_opener import PrOpener, SubprocessPrOpener
from smith_acp.services.smith_impl.worktree_baseliner import (
    SubprocessWorktreeBaseliner,
    WorktreeBaseliner,
)
from smith_acp.shared import AnthropicLlmClient
from smith_acp.shared.anderson_factory import AndersonFactory
from smith_acp.shared.llm_client import LlmClient
from smith_acp.state import WatchdogConfig
from smith_acp.worker.local_anderson_factory import LocalAndersonFactory


@dataclass(frozen=True)
class SmithImplDeps:
    """Production deps for the smith-impl worker handler."""

    llm: LlmClient
    anderson_factory: AndersonFactory
    claimer: JiraClaimer
    pr_opener: PrOpener
    baseliner: WorktreeBaseliner


@dataclass(frozen=True)
class SmithFixerDeps:
    """Production deps for the smith-fixer worker handler.

    ThreadResolver + SummaryCommentPoster are intentionally omitted —
    post-run actions need per-thread validation data that FixerOutcome
    doesn't expose. Deferred to a Phase 4.5 follow-on.
    """

    llm: LlmClient
    anderson_factory: AndersonFactory
    pusher: GitPusher
    fetcher: ThreadFetcher


@dataclass(frozen=True)
class AndersonDeps:
    """Production deps for the anderson worker handler."""

    llm: LlmClient


def build_smith_impl_deps(config: WatchdogConfig) -> SmithImplDeps:
    llm = AnthropicLlmClient()
    return SmithImplDeps(
        llm=llm,
        anderson_factory=LocalAndersonFactory(llm=llm),
        claimer=AcliJiraClaimer(target_status=config.jira_claim_status),
        pr_opener=SubprocessPrOpener(),
        baseliner=SubprocessWorktreeBaseliner(),
    )


def build_smith_fixer_deps(config: WatchdogConfig) -> SmithFixerDeps:
    del config
    llm = AnthropicLlmClient()
    return SmithFixerDeps(
        llm=llm,
        anderson_factory=LocalAndersonFactory(llm=llm),
        pusher=SubprocessGitPusher(),
        fetcher=GhThreadFetcher(),
    )


def build_anderson_deps(config: WatchdogConfig) -> AndersonDeps:
    del config
    return AndersonDeps(llm=AnthropicLlmClient())
