"""Tests for SubprocessWorkerSpawner (with injected subprocess + ACP)."""
from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from pydantic import BaseModel

from smith_acp.protocol import ImplementTicketInput, ImplementTicketOutcome
from smith_acp.watchdog.worker_spawner import (
    SubprocessWorkerSpawner,
    WorkerRunError,
    WorkerSpawnTimeoutError,
)


def _input(tmp_path: Path) -> ImplementTicketInput:
    target = tmp_path / "repo"
    target.mkdir()
    return ImplementTicketInput(
        ticket_key="APP-42",
        target_repo=target,
        branch="task/x",
        worktree=tmp_path / "wt",
    )


def _fake_process(returncode: int = 0) -> Any:
    proc = MagicMock()
    proc.returncode = returncode

    async def fake_wait() -> int:
        return returncode

    proc.wait = fake_wait
    return proc


class TestSubprocessWorkerSpawner:
    @pytest.mark.asyncio
    async def test_happy_path_round_trip(self, tmp_path: Path) -> None:
        canned = ImplementTicketOutcome(result="success", pr_url="https://x/pull/1")
        captured_argv: list[list[str]] = []

        async def fake_exec(*args: str, **_kw: Any) -> Any:
            captured_argv.append(list(args))
            sockets = tmp_path / "sockets"
            sockets.mkdir(parents=True, exist_ok=True)
            # Touch the socket so _wait_for_socket sees it.
            sock_idx = args.index("--socket") + 1
            Path(args[sock_idx]).touch()
            return _fake_process(returncode=0)

        async def fake_acp_run(
            sock: Path, role: str, input: BaseModel,
        ) -> BaseModel:
            del sock, role, input
            return canned

        spawner = SubprocessWorkerSpawner(
            socket_dir=tmp_path / "sockets",
            subprocess_exec=fake_exec,
            acp_client_run=fake_acp_run,
            socket_wait_timeout=2.0,
        )
        result = await spawner.spawn(role="smith-impl", input=_input(tmp_path))

        assert result == canned
        assert len(captured_argv) == 1
        argv = captured_argv[0]
        assert "smith_acp.worker" in argv
        assert argv[argv.index("--role") + 1] == "smith-impl"
        assert "--socket" in argv

    @pytest.mark.asyncio
    async def test_socket_never_appears_raises_timeout(
        self, tmp_path: Path,
    ) -> None:
        async def fake_exec(*args: str, **_kw: Any) -> Any:
            del args
            # Don't touch the socket — simulates a hung worker.
            return _fake_process(returncode=0)

        spawner = SubprocessWorkerSpawner(
            socket_dir=tmp_path / "sockets",
            subprocess_exec=fake_exec,
            socket_wait_timeout=0.2,
        )
        with pytest.raises(WorkerSpawnTimeoutError):
            await spawner.spawn(role="smith-impl", input=_input(tmp_path))

    @pytest.mark.asyncio
    async def test_non_zero_exit_raises_run_error(self, tmp_path: Path) -> None:
        async def fake_exec(*args: str, **_kw: Any) -> Any:
            sockets = tmp_path / "sockets"
            sockets.mkdir(parents=True, exist_ok=True)
            sock_idx = args.index("--socket") + 1
            Path(args[sock_idx]).touch()
            return _fake_process(returncode=2)

        async def fake_acp_run(
            sock: Path, role: str, input: BaseModel,
        ) -> BaseModel:
            del sock, role, input
            return ImplementTicketOutcome(result="success", pr_url="x")

        spawner = SubprocessWorkerSpawner(
            socket_dir=tmp_path / "sockets",
            subprocess_exec=fake_exec,
            acp_client_run=fake_acp_run,
            socket_wait_timeout=2.0,
        )
        with pytest.raises(WorkerRunError, match="returncode 2"):
            await spawner.spawn(role="smith-impl", input=_input(tmp_path))

    @pytest.mark.asyncio
    async def test_socket_cleaned_up_after_run(self, tmp_path: Path) -> None:
        """The UDS file must be removed after spawn() returns."""
        captured_sock_paths: list[Path] = []

        async def fake_exec(*args: str, **_kw: Any) -> Any:
            sockets = tmp_path / "sockets"
            sockets.mkdir(parents=True, exist_ok=True)
            sock_idx = args.index("--socket") + 1
            sock = Path(args[sock_idx])
            sock.touch()
            captured_sock_paths.append(sock)
            return _fake_process(returncode=0)

        async def fake_acp_run(
            sock: Path, role: str, input: BaseModel,
        ) -> BaseModel:
            del sock, role, input
            return ImplementTicketOutcome(result="success", pr_url="x")

        spawner = SubprocessWorkerSpawner(
            socket_dir=tmp_path / "sockets",
            subprocess_exec=fake_exec,
            acp_client_run=fake_acp_run,
        )
        await spawner.spawn(role="smith-impl", input=_input(tmp_path))

        assert len(captured_sock_paths) == 1
        assert not captured_sock_paths[0].exists()

    @pytest.mark.asyncio
    async def test_socket_cleaned_up_on_exception(self, tmp_path: Path) -> None:
        """The UDS file must be removed even when spawn() raises."""
        captured_sock_paths: list[Path] = []

        async def fake_exec(*args: str, **_kw: Any) -> Any:
            sockets = tmp_path / "sockets"
            sockets.mkdir(parents=True, exist_ok=True)
            sock_idx = args.index("--socket") + 1
            sock = Path(args[sock_idx])
            sock.touch()
            captured_sock_paths.append(sock)
            return _fake_process(returncode=2)

        async def fake_acp_run(
            sock: Path, role: str, input: BaseModel,
        ) -> BaseModel:
            del sock, role, input
            return ImplementTicketOutcome(result="success", pr_url="x")

        spawner = SubprocessWorkerSpawner(
            socket_dir=tmp_path / "sockets",
            subprocess_exec=fake_exec,
            acp_client_run=fake_acp_run,
        )
        with pytest.raises(WorkerRunError):
            await spawner.spawn(role="smith-impl", input=_input(tmp_path))
        assert not captured_sock_paths[0].exists()
