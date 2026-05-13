"""Subprocess argv guard — block network-going subprocess calls in tests.

install_guards(monkeypatch) wraps the standard subprocess + asyncio
surfaces. Each wrapper inspects argv: if it matches a network-going
command, raises ExternalCallBlockedError. Otherwise delegates to the
original implementation.

Production-wrapper tests in later phases use pytest-subprocess (fp
fixture) for per-test mocking. fp's patches shadow these wrappers via
standard monkeypatch LIFO; on teardown, the wrappers re-assert.
"""
from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from typing import Any

from smith_acp.testing.external_call_blocked_error import ExternalCallBlockedError
from smith_acp.testing.network_argv_denylist import is_network_command


def _coerce_argv(args: Any) -> Sequence[str]:
    """subprocess accepts list[str] | tuple | str (shell=True). Normalise to list[str]."""
    if isinstance(args, str):
        return [args]
    if isinstance(args, list | tuple):
        return [str(a) for a in args]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    return []


def _wrap_sync(original: Callable[..., Any]) -> Callable[..., Any]:
    def wrapper(args: Any, *rest: Any, **kwargs: Any) -> Any:
        argv = _coerce_argv(args)
        if is_network_command(argv):
            raise ExternalCallBlockedError(argv=argv)
        return original(args, *rest, **kwargs)
    return wrapper


def _wrap_async_exec(original: Callable[..., Any]) -> Callable[..., Any]:
    async def wrapper(*args: str, **kwargs: Any) -> Any:
        if is_network_command(list(args)):
            raise ExternalCallBlockedError(argv=list(args))
        return await original(*args, **kwargs)
    return wrapper


def install_guards(monkeypatch: Any) -> None:
    """Install the guards on subprocess + asyncio surfaces.

    Caller owns the monkeypatch lifetime (the autouse fixture in conftest.py).
    """
    import asyncio

    monkeypatch.setattr(subprocess, "run", _wrap_sync(subprocess.run))
    monkeypatch.setattr(subprocess, "Popen", _wrap_sync(subprocess.Popen))
    monkeypatch.setattr(subprocess, "call", _wrap_sync(subprocess.call))
    monkeypatch.setattr(subprocess, "check_call", _wrap_sync(subprocess.check_call))
    monkeypatch.setattr(subprocess, "check_output", _wrap_sync(subprocess.check_output))
    monkeypatch.setattr(
        asyncio, "create_subprocess_exec",
        _wrap_async_exec(asyncio.create_subprocess_exec),
    )
