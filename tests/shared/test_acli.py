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
