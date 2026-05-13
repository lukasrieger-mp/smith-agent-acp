"""Confirm pytest-subprocess's `fp` fixture shadows the autouse argv guard.

Phase 8b+ production-wrapper tests will use `fp` to mock gh/git/etc.
This test verifies the layering works end-to-end before any wrapper
tests rely on it.
"""
from __future__ import annotations

import asyncio
import subprocess

import pytest
from pytest_subprocess.fake_process import FakeProcess


class TestPytestSubprocessShadowsGuard:
    def test_fp_can_mock_blocked_gh(self, fp: FakeProcess) -> None:
        """fp.register replaces subprocess.run; the autouse guard yields to fp."""
        fp.register(["gh", "pr", "create"], stdout=b"https://github.com/x/y/pull/1\n")
        result = subprocess.run(
            ["gh", "pr", "create"],
            capture_output=True,
        )
        assert result.stdout == b"https://github.com/x/y/pull/1\n"
        assert ["gh", "pr", "create"] in fp.calls

    def test_fp_can_mock_blocked_git_push(self, fp: FakeProcess) -> None:
        fp.register(["git", "push", "origin", "main"], returncode=0)
        result = subprocess.run(
            ["git", "push", "origin", "main"],
            capture_output=True,
        )
        assert result.returncode == 0

    @pytest.mark.asyncio
    async def test_fp_works_with_async_exec(self, fp: FakeProcess) -> None:
        fp.register(["gh", "pr", "list"], stdout=b"[]\n")
        proc = await asyncio.create_subprocess_exec(
            "gh",
            "pr",
            "list",
            stdout=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        assert stdout == b"[]\n"


class TestPytestMockAvailable:
    """Smoke: pytest-mock's mocker fixture is wired and works."""

    def test_mocker_patches_attribute(self, mocker: pytest.MonkeyPatch) -> None:
        import smith_acp.testing.network_argv_denylist as mod

        mocker.patch.object(mod, "is_network_command", return_value=False)  # type: ignore[attr-defined]
        assert mod.is_network_command(["gh"]) is False
