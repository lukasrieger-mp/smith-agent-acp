# Smith Agent — ACP rebuild

A from-scratch rebuild of [smith-agent](https://github.com/lukasrieger-mp/smith-agent)
on top of the **Agent Communication Protocol (ACP)** and the Claude
Agent SDK.

## Why

The original `smith-agent` is a Claude Code plugin built on top of the
**agent-teams** substrate. Two days of real use surfaced a class of
problems we can no longer patch:

- Routing, cap enforcement, role separation, and lifecycle decisions
  are encoded as **prose the LLM must internalize and obey**.
  LLMs drift; every drift becomes a new patch on the persona prompt;
  the persona grows; the patches start contradicting each other.
- The lead can't be a managed agent (agent-teams structural
  constraint), so we can't control its model, system prompt, or
  context independently.
- Teammates can self-terminate, reach for the wrong tool, narrate
  verbosely — all are LLM-rule-following failures with no
  code-level enforcement.

**The rebuild moves every contract-bearing decision into code** and
reduces the LLMs to what they're actually good at: writing specs,
reviewing diffs, triaging findings. Orchestration, state, caps,
escalation, and inter-agent contracts all become deterministic
mechanisms in a daemon — not rules an agent might forget.

## Architecture (sketch — design doc lands next)

- Each agent (watchdog, smith-impl, smith-fixer, anderson) runs as
  its own **ACP service** in its own process.
- Daemon owns dispatch, cap, state, escalation — all code, all
  testable.
- Smith and Anderson workers use the **Claude Agent SDK** to call
  Anthropic's API, with explicit CLAUDE.md hierarchy loading per
  worker.
- The Claude Code plugin layer survives only as the thin operator UI
  (slash commands → ACP RPC stubs).

## Status

Day 0. Design doc next. Implementation will follow the same
brainstorm → spec → plan → subagent-driven-implementation flow we
used in the original repo.

## Relationship to smith-agent

`smith-agent` stays as-is for reference. This repo is the new
canonical implementation once it reaches feature parity. No code is
copied verbatim — the rebuild starts from the protocol, the daemon
boundaries, and the worker contracts, not from the existing scripts.
