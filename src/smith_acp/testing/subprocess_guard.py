"""Subprocess argv guard — block network-going subprocess calls in tests.

install_guards(monkeypatch) wraps the standard subprocess + asyncio
surfaces. Each wrapper inspects argv: if it matches a network-going
command, raises ExternalCallBlockedError. Otherwise delegates to the
original implementation.

Production-wrapper tests in later phases use pytest-subprocess (fp
fixture) for per-test mocking. When pytest-subprocess's ProcessDispatcher
is active (fp fixture is in scope), the guard yields to it: any registered
command passes through to fp's fake Popen; unregistered network commands
are still blocked by fp's own ProcessNotRegisteredError.
"""
from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from typing import Any

from smith_acp.testing.external_call_blocked_error import ExternalCallBlockedError
from smith_acp.testing.network_argv_denylist import is_network_command


def _is_fake_process_active() -> bool:
    """Return True if pytest-subprocess's ProcessDispatcher is currently patching Popen.

    When the fp fixture is active, subprocess.Popen has been replaced with
    FakePopenWrapper.  We detect this by checking whether the ProcessDispatcher
    has any registered FakeProcess instances.  This is intentionally loose: we
    do not import pytest_subprocess at module load time so the guard can be used
    without pytest-subprocess installed.
    """
    try:
        from pytest_subprocess.process_dispatcher import (  # type: ignore[import-untyped]
            ProcessDispatcher,
        )

        return bool(ProcessDispatcher.process_list)
    except ImportError:
        return False


def _coerce_argv(args: Any) -> Sequence[str]:
    """subprocess accepts list[str] | tuple | str (shell=True). Normalise to list[str]."""
    if isinstance(args, str):
        return [args]
    if isinstance(args, list | tuple):
        return [str(a) for a in args]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    return []


def _wrap_sync(original: Callable[..., Any]) -> Callable[..., Any]:
    def wrapper(args: Any, *rest: Any, **kwargs: Any) -> Any:
        # If pytest-subprocess fp fixture is active, yield to it.  fp will
        # raise ProcessNotRegisteredError for unregistered commands — which is
        # fine: tests that use fp are expected to register the commands they
        # need.
        if _is_fake_process_active():
            return original(args, *rest, **kwargs)
        argv = _coerce_argv(args)
        if is_network_command(argv):
            raise ExternalCallBlockedError(argv=argv)
        return original(args, *rest, **kwargs)

    return wrapper


def _wrap_async_exec(original: Callable[..., Any]) -> Callable[..., Any]:
    async def wrapper(*args: str, **kwargs: Any) -> Any:
        if _is_fake_process_active():
            return await original(*args, **kwargs)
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
        asyncio,
        "create_subprocess_exec",
        _wrap_async_exec(asyncio.create_subprocess_exec),
    )
