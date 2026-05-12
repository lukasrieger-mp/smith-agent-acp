"""Watchdog pollers — async tasks that emit typed notifications.

Three pollers run as long-lived asyncio tasks inside the daemon:
  - JiraPoller        — scans JIRA for new candidates
  - PrCommentsPoller  — per-PR scan for unresolved review threads
  - StopSentinelPoller — watches the STOP marker file

Each poller publishes typed Notifications via an injected NotificationSink.
External I/O (gh, JIRA, filesystem) lives behind Protocol-injected fetchers
so tests can drive cycles without external services.
"""
from __future__ import annotations

from smith_acp.watchdog.pollers.cadence import (
    CadenceUpdate,
    compute_next_interval,
)
from smith_acp.watchdog.pollers.jira_candidate_fetcher import (
    FakeJiraCandidateFetcher,
    JiraCandidateFetcher,
)
from smith_acp.watchdog.pollers.jira_poller import JiraPoller
from smith_acp.watchdog.pollers.notification_sink import (
    FakeNotificationSink,
    NotificationSink,
)
from smith_acp.watchdog.pollers.pr_comments_fetcher import (
    FakePrCommentsFetcher,
    PrCommentsFetcher,
    PrThreadsSnapshot,
)
from smith_acp.watchdog.pollers.pr_comments_poller import PrCommentsPoller
from smith_acp.watchdog.pollers.stop_file_watcher import (
    FakeStopFileWatcher,
    StopFileWatcher,
)
from smith_acp.watchdog.pollers.stop_sentinel_poller import StopSentinelPoller

__all__ = [
    "CadenceUpdate",
    "FakeJiraCandidateFetcher",
    "FakeNotificationSink",
    "FakePrCommentsFetcher",
    "FakeStopFileWatcher",
    "JiraCandidateFetcher",
    "JiraPoller",
    "NotificationSink",
    "PrCommentsFetcher",
    "PrCommentsPoller",
    "PrThreadsSnapshot",
    "StopFileWatcher",
    "StopSentinelPoller",
    "compute_next_interval",
]
