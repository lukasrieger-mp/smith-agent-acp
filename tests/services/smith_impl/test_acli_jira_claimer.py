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
             "--key", "APP-1",
             "--labels", "frontend,smith-implementing", "--yes"],
            returncode=0,
        )
        result = await _claimer().claim(ticket_key="APP-1")
        assert result.success
        # All three expected commands were registered and consumed.
        view_argv = ["acli", "jira", "workitem", "view", "--key", "APP-1",
                     "--fields", "labels", "--json"]
        transition_argv = ["acli", "jira", "workitem", "transition",
                           "--key", "APP-1", "--status", "In Progress", "--yes"]
        edit_argv = ["acli", "jira", "workitem", "edit",
                     "--key", "APP-1",
                     "--labels", "frontend,smith-implementing", "--yes"]
        assert view_argv in fp.calls
        assert transition_argv in fp.calls
        assert edit_argv in fp.calls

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
        # Only two acli commands ran — the edit was skipped.
        edit_argv = ["acli", "jira", "workitem", "edit",
                     "--key", "APP-1",
                     "--labels", "smith-implementing", "--yes"]
        assert edit_argv not in fp.calls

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
        # No transition attempted.
        transition_argv = ["acli", "jira", "workitem", "transition",
                           "--key", "BAD", "--status", "In Progress", "--yes"]
        assert transition_argv not in fp.calls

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

    @pytest.mark.asyncio
    async def test_label_edit_failure_returns_outcome(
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
            stderr="Permission denied",
            returncode=2,
        )
        result = await _claimer().claim(ticket_key="APP-1")
        assert not result.success
        assert "label edit failed" in (result.error_message or "")
