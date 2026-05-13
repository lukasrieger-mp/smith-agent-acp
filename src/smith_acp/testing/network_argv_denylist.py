"""Pure function: classify a subprocess argv as network-going or local-only."""
from __future__ import annotations

from collections.abc import Sequence

_NETWORK_COMMANDS: frozenset[str] = frozenset({
    "gh", "curl", "wget", "ssh", "scp",
})

_NETWORK_GIT_SUBCOMMANDS: frozenset[str] = frozenset({
    "push", "fetch", "pull", "clone", "ls-remote", "remote",
})


def is_network_command(argv: Sequence[str]) -> bool:
    """Return True if argv invokes a command that talks over the network."""
    if not argv:
        return False
    cmd = argv[0]
    # Strip a leading path (e.g. /usr/local/bin/gh → gh)
    if "/" in cmd:
        cmd = cmd.rsplit("/", 1)[-1]
    return (
        cmd in _NETWORK_COMMANDS
        or (cmd == "git" and len(argv) > 1 and argv[1] in _NETWORK_GIT_SUBCOMMANDS)
    )
