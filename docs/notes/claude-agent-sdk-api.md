# claude-agent-sdk API survey (installed version 0.1.81)

Reference for Phase 3 wiring of `AnthropicLlmClient.call()` and the test-mocking
strategy used by every worker that lands on the real SDK. All API claims trace
back to source paths under `.venv/lib/python3.12/site-packages/claude_agent_sdk/`.

## Overview

- **Version**: `0.1.81` (`claude_agent_sdk/_version.py`).
- **Wire model**: the SDK does **not** call `api.anthropic.com` over HTTPS itself.
  It spawns the Claude Code CLI as a **subprocess** (`SubprocessCLITransport` in
  `_internal/transport/subprocess_cli.py`) and exchanges newline-delimited JSON
  messages over stdin/stdout. Therefore:
    - There is no `httpx.AsyncClient` to intercept with `respx`.
    - There is no `anthropic.AsyncAnthropic` instance to monkeypatch.
    - The single seam for tests is `claude_agent_sdk.query` itself.
- **Top-level entry point**: `claude_agent_sdk.query` — an async generator
  function. There is also `ClaudeSDKClient` for bidirectional / multi-turn
  sessions (not what `AnthropicLlmClient.call()` needs).
- **Top-level exports of interest for Phase 3**:
  `query`, `ClaudeAgentOptions`, `AssistantMessage`, `UserMessage`,
  `SystemMessage`, `ResultMessage`, `TextBlock`, `ThinkingBlock`, `ToolUseBlock`,
  `Message`, `ContentBlock`, plus a large pile of hook / session / MCP types
  that Phase 3 ignores. Plugin loading hooks (`SdkPluginConfig`,
  `AgentDefinition`) are deferred to Phase 5.

## Entry-point API

`claude_agent_sdk.query` is a **keyword-only async generator** that yields
`Message` dataclass instances:

```python
# claude_agent_sdk/query.py
async def query(
    *,
    prompt: str | AsyncIterable[dict[str, Any]],
    options: ClaudeAgentOptions | None = None,
    transport: Transport | None = None,
) -> AsyncIterator[Message]:
    ...
```

Usage shape:

```python
import claude_agent_sdk
from claude_agent_sdk import ClaudeAgentOptions

options = ClaudeAgentOptions(
    system_prompt="You are ...",
    model="claude-opus-4-7",
)
async for message in claude_agent_sdk.query(prompt="user prompt here", options=options):
    ...  # collect TextBlocks from AssistantMessage.content
```

Stateless / unidirectional — fire-and-forget. Each `query()` call spins up a
fresh CLI subprocess; there is no shared connection or session between calls.

## System + user prompts

- **System prompt**: passed via `ClaudeAgentOptions.system_prompt: str | SystemPromptPreset | SystemPromptFile | None`
  (`claude_agent_sdk/types.py` line ~1604). A plain `str` is a custom system
  prompt. A `{"type": "preset", "preset": "claude_code"}` dict uses the CLI's
  default system prompt. Phase 3 always passes a `str`.
- **User prompt**: passed positionally (via keyword) as `query(prompt="...")`.
  For multi-turn streaming there's an `AsyncIterable[dict]` form; we don't use
  it.
- **Model**: `ClaudeAgentOptions.model: str | None`. Phase 3 sets this to
  `self.model` so the CLI subprocess uses the model we asked for.

## Message stream / response shape

`query()` yields a heterogenous stream of `Message` dataclasses. Relevant ones
(`claude_agent_sdk/types.py`):

```python
@dataclass
class AssistantMessage:
    content: list[ContentBlock]
    model: str
    error: AssistantMessageError | None = None
    stop_reason: str | None = None
    ...

@dataclass
class TextBlock:
    text: str

# Other ContentBlock variants Phase 3 doesn't read into:
# ThinkingBlock, ToolUseBlock, ToolResultBlock, ServerToolUseBlock, ServerToolResultBlock.

@dataclass
class ResultMessage(SystemMessage):
    # subtype="result", with cost / usage etc in `data`.
    ...
```

For a single-turn structured-output call we only need the **concatenated text
of all `TextBlock`s across all `AssistantMessage`s**. Any non-text blocks (e.g.
the model decided to call a tool) are an error from the caller's perspective —
Phase 3 doesn't supply tools, so they shouldn't appear.

## Structured output

**There is no native structured-output mode** in this SDK (no `response_format`,
no `tool_choice="json"` helper). The model returns free-form text. The pattern
is therefore:

1. Build the JSON schema from `output_type.model_json_schema()`.
2. Embed it in the system prompt with a "respond with JSON matching this
   schema, no prose" instruction.
3. Concatenate `TextBlock.text` across all `AssistantMessage`s in the stream.
4. `output_type.model_validate_json(raw)` to get a typed instance.
5. If the model returned non-JSON or schema-violating JSON, `pydantic.ValidationError`
   bubbles up to the caller (which is the desired failure mode for Phase 3).

We could later switch to tool-call extraction (define a single `record_output`
tool whose input schema is the pydantic schema, and pull the tool-call args
out), but that's overkill for Phase 3 — the prompt-driven approach matches
how `FakeLlmClient` and worker tests treat the LLM (string-in, typed-out).

## Tools (Phase 5 territory)

`ClaudeAgentOptions` has three relevant fields:

- `tools: list[str] | ToolsPreset | None` — built-in CLI tools to enable.
  `[]` disables all built-ins (what Phase 3 wants — we just want a pure
  text completion).
- `allowed_tools: list[str]` — names auto-allowed without prompting.
- `mcp_servers: dict[str, McpServerConfig] | str | Path` — additional
  MCP servers (in-process via `create_sdk_mcp_server` or external).
- `can_use_tool: CanUseTool | None` — permission callback.

For Phase 3 (`.call()`) we set `tools=[]` to make sure the model can't escape
into a tool call.

## Plugin loading (Phase 5 territory)

Two relevant types:

- `SdkPluginConfig` — config for SDK-side plugins (`claude_agent_sdk/types.py`).
- `AgentDefinition` — declarative agent definitions, the mechanism the CLI
  exposes for invoking superpowers-style "skills".

The CLI itself (`ClaudeAgentOptions.cli_path`) hosts the plugin loader; the
SDK just forwards plugin config through to the subprocess. When Phase 5
wires `.invoke_skill()`, the path will be: configure `ClaudeAgentOptions`
with the plugin manifest, call `query()` with a prompt that asks the model
to invoke the named skill, and parse the resulting `ToolResultBlock` (or
final assistant message) to extract the artifact path.

Phase 3 does not exercise any of this and `invoke_skill()` stays raising
`NotImplementedError`.

## Mocking strategy

The SDK exposes `query` as a module-level async generator function. That is
the **only seam** worth mocking. Internals (`InternalClient`,
`SubprocessCLITransport`) are private and changing them between SDK versions
is a non-goal.

Recommended pattern:

```python
import claude_agent_sdk
import pytest
from pydantic import BaseModel

class _Out(BaseModel):
    summary: str
    confidence: int

@pytest.mark.asyncio
async def test_call_returns_typed_output(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    async def fake_query(*, prompt, options=None, transport=None):
        # Record what was sent so the test can assert on it.
        captured["prompt"] = prompt
        captured["options"] = options
        # Yield exactly one AssistantMessage with a single TextBlock
        # whose text is the JSON the model would have produced.
        yield claude_agent_sdk.AssistantMessage(
            content=[claude_agent_sdk.TextBlock(
                text='{"summary": "ok", "confidence": 90}'
            )],
            model="claude-opus-4-7",
        )

    monkeypatch.setattr(claude_agent_sdk, "query", fake_query)

    client = AnthropicLlmClient()
    result = await client.call(system="sys", user="usr", output_type=_Out)
    assert result == _Out(summary="ok", confidence=90)
    assert captured["prompt"] == "usr"
    assert captured["options"].system_prompt.startswith("sys")  # schema is appended
```

Notes on this pattern:

- **Patch at the package, not the module-of-use.** `AnthropicLlmClient`
  imports the function via `import claude_agent_sdk` and calls
  `claude_agent_sdk.query(...)`. The `monkeypatch` targets the package
  attribute, which is the live name our code resolves at call time.
- The fake must be an **async generator** (`async def ... yield ...`),
  matching the real `query()` signature. Returning an async iterator
  from a regular `async def` also works.
- Yield real `AssistantMessage` / `TextBlock` dataclass instances —
  the production code reads `block.text`, so anything duck-typed would
  also work, but using the real types keeps pyright happy in tests.
- No event loop / no subprocess / no network. Pure in-memory.
- Errors are modelled by yielding an `AssistantMessage` with a non-text
  block, by yielding garbage text and letting `pydantic.ValidationError`
  fire, or by raising from inside the fake (the real SDK raises
  `ClaudeSDKError` subclasses — `CLIConnectionError`, `ProcessError`,
  `CLIJSONDecodeError`).

For Phase 3 we only need the happy path, malformed JSON, and a
prompt-passthrough assertion. Future phases that exercise tool calls or
plugin invocation will yield `ToolUseBlock` / `ToolResultBlock` from the
same fake.

## Quirks / open questions

- The CLI must be installed for any real call to work — `CLINotFoundError`
  fires if it isn't. Not a Phase 3 problem because tests monkeypatch the
  seam above.
- `system_prompt` accepts either a string or a `SystemPromptPreset` dict; we
  always pass a string (custom system prompt). The CLI's *default* Claude Code
  system prompt is NOT what we want — Phase 3 sends bespoke prompts driven
  by `LlmPrompt`-style records.
- `query()` is keyword-only — all four call sites (Phase 3+ workers) must
  remember to spell out `prompt=`, `options=`.
- The stream may yield `SystemMessage`/`ResultMessage` interleaved with
  `AssistantMessage`. Phase 3 ignores them, harvesting only `TextBlock` text
  from `AssistantMessage.content`. If there are zero `AssistantMessage`s or
  zero `TextBlock`s, that's a runtime error.
- The model name passed in via `ClaudeAgentOptions.model` is forwarded to
  the CLI verbatim. The CLI is what ultimately validates it. Phase 3 default
  is `"claude-opus-4-7"` (the user's chosen model per `AnthropicLlmClient.__init__`).
- No native JSON-mode means schema violations only surface at
  `model_validate_json` time. This is fine for Phase 3 (caller gets a
  `pydantic.ValidationError`), but if reliability becomes a problem we'd
  move to the tool-call extraction pattern.
- Multiple `AssistantMessage`s in one stream is possible (the model can
  produce partial messages). We concatenate the text of *all* of them in
  order. If pieces of JSON split across messages, the concatenation still
  parses correctly.
