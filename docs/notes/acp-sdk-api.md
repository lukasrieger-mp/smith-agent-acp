# acp-sdk API survey (installed version 1.0.3)

Reference for Phase 2 design work — captured by reading the installed package
under `.venv/lib/python3.12/site-packages/acp_sdk/`. All API claims trace back
to source paths cited inline.

Copyright on every file: "BeeAI a Series of LF Projects, LLC". License Apache-2.0.

## Package overview

- **Version**: `1.0.3` (`acp_sdk/version.py` reads `importlib.metadata.version("acp-sdk")`).
- **Top-level exports** (`acp_sdk/__init__.py`) are everything from `acp_sdk.models.*` plus `__version__`. Server- and client-side classes live in submodules and are NOT re-exported at the package root.
- **Layout**:
  - `acp_sdk.models` — pydantic schemas for the wire protocol (Run, Event, Message, AgentManifest, RunCreate/Read/Cancel/Resume requests+responses, errors).
  - `acp_sdk.server` — `Server`, `create_app`, agent decorator/base class, `Context`, store implementations, executor.
  - `acp_sdk.client` — `Client` (httpx + SSE).
  - `acp_sdk.shared` — `ResourceLoader`, `ResourceStore` (obstore-backed resource handling, used for session history).
  - `acp_sdk.instrumentation` — OpenTelemetry tracer hook (`get_tracer()`).
- **Wire layer**: ACP 1.x is HTTP/JSON with **SSE** for streaming. The server is a FastAPI app; the client uses `httpx.AsyncClient` + `httpx-sse`. There is no custom wire framing, no gRPC, no JSON-RPC.

## Server

Class: `acp_sdk.server.Server` (`acp_sdk/server/server.py`).

### Construction

```python
server = Server()
# Attributes:
#   server.agents:  list[AgentManifest]
#   server.server:  uvicorn.Server | None  (set on serve())
```

No constructor arguments. State is mutated via `register()` / `agent()` decorator.

### Declaring agents

Two equivalent styles.

**1. Decorator on a function** (the common path).

```python
from acp_sdk.server import Server, Context
from acp_sdk.models import Message, MessagePart

server = Server()

@server.agent(name="my_agent", description="docs go here")
async def my_agent(input: list[Message], context: Context):
    # async generator / coroutine / sync generator / plain function all supported
    yield MessagePart(content="hello ")
    yield "world"  # bare str is wrapped to MessagePart
```

The decorator on `Server.agent(name, description, input_content_types, output_content_types, *, metadata)` introspects the function via `inspect`:
- async generator → `AsyncGenDecoratorAgent`
- coroutine → `CoroDecoratorAgent`
- sync generator → `GenDecoratorAgent` (runs in `ThreadPoolExecutor`)
- plain function → `FuncDecoratorAgent` (runs in `ThreadPoolExecutor`)

The function must take `input: list[Message]` and optionally `context: Context`. The second positional arg, if present, MUST be named `context` (enforced).

**2. Subclass `AgentManifest`** (`acp_sdk/server/agent.py`).

```python
class MyAgent(AgentManifest):
    name = "my_agent"
    description = "..."
    async def run(self, input: list[Message], context: Context) -> AsyncGenerator[RunYield, RunYieldResume]:
        yield "hello"

server.register(MyAgent())
```

`Agent` is exported as an alias for `AgentManifest` server-side. Note: the server's `AgentManifest` (an ABC with a `run` method) is a different class from the pydantic `AgentManifest` in `acp_sdk.models` (the wire-level descriptor). Both names exist; the server-side class is what your agent code subclasses, the models-level one is the JSON payload on `/agents` endpoints.

### Binding to a transport

`Server.serve(...)` and `Server.run(...)` (the sync `asyncio.run` wrapper) take ~50 kwargs that are passed through to `uvicorn.Config`. The relevant ones for transport:

```python
host: str = "127.0.0.1"
port: int = 8000
uds:  str | None = None    # Unix domain socket path
fd:   int | None = None    # pre-bound file descriptor
```

`run()` itself signs off as:

```python
def run(*, configure_logger=True, configure_telemetry=False, self_registration=True,
        store=None, resource_store=None, resource_loader=None,
        forward_resources=True, forward_base_url=None,
        host="127.0.0.1", port=8000, uds=None, fd=None, ...uvicorn kwargs...): ...
```

There is also a `lifespan` async context manager method that can be overridden by subclassing `Server`.

### Other knobs

- `self_registration` (default `True`): if `PRODUCTION_MODE` env is not set, the server tries to register itself with the beeai platform at `PLATFORM_URL` (default `http://127.0.0.1:8333`). **Must be set to `False` for Smith's standalone daemon use**, or `PRODUCTION_MODE=1` must be in env. See `Server._register_agent()`.
- `store`: `Store | None` — pluggable run/session storage. Defaults to `MemoryStore(limit=1000, ttl=timedelta(hours=1))`. Implementations: `MemoryStore`, `RedisStore`, `PostgreSQLStore` (all from `acp_sdk.server.store`).
- `resource_store`, `resource_loader`, `forward_resources`, `forward_base_url` — for the `/resources/{id}` endpoint backing session history.

### ASGI escape hatch

`create_app(*agents, store=..., resource_store=..., resource_loader=..., forward_resources=True, forward_base_url=None, lifespan=None, dependencies=None, enable_playground_cors=True) -> FastAPI` (`acp_sdk/server/app.py`) returns the bare FastAPI app. Phase 2 can use this to bypass `Server.serve()` entirely and drive uvicorn / hypercorn directly when more control is needed (e.g., binding to a pre-opened socket, custom shutdown sequencing).

## HTTP endpoints (the wire protocol)

Inferred from `create_app()`:

| Method | Path | Body | Response |
|---|---|---|---|
| GET  | `/ping` | — | `PingResponse` (empty) |
| GET  | `/agents` | — | `AgentsListResponse` |
| GET  | `/agents/{name}` | — | `AgentReadResponse` (== `AgentManifest`) |
| POST | `/runs` | `RunCreateRequest` | `RunCreateResponse` (sync/async) **or SSE stream** of `Event` |
| GET  | `/runs/{run_id}` | — | `Run` |
| GET  | `/runs/{run_id}/events` | — | `RunEventsListResponse` |
| POST | `/runs/{run_id}` | `RunResumeRequest` | `Run` or SSE stream |
| POST | `/runs/{run_id}/cancel` | — | `Run` (202 Accepted) |
| GET  | `/sessions/{session_id}` | — | `SessionReadResponse` (== `Session`) |
| GET  | `/resources/{resource_id}` | — | `StreamingResponse` of bytes (only if `forward_resources=True`) |

A custom response header `Run-ID: <uuid>` is set on `POST /runs` regardless of mode.

## Agent declaration — input/output typing

Inputs are always `list[Message]`. Outputs are whatever the agent yields. The executor (`acp_sdk/server/executor.py`, `Executor._execute`) interprets each yielded value:

```python
RunYield = Message | MessagePart | str | AwaitRequest | BaseModel | dict | None | Exception
RunYieldResume = AwaitResume | None
```

- `MessagePart` or `str` → appended to the current open agent message; emits `MessagePartEvent`. Opens a new message + emits `MessageCreatedEvent` if no message is open. Bare `str` is wrapped as `MessagePart(content=str)`.
- `Message` → flushes any open message, emits `MessageCreatedEvent` + a `MessagePartEvent` per part + `MessageCompletedEvent`.
- `AwaitRequest` (= `MessageAwaitRequest`) → emits `RunAwaitingEvent`, blocks until client posts a `RunResumeRequest`, then emits `RunInProgressEvent`. Resume value is `AwaitResume` (= `MessageAwaitResume`).
- `None` → flushes any open message (sentinel for "end of message").
- `BaseModel` (any other pydantic model) or plain `dict` → emitted as `GenericEvent` with the payload wrapped in `AnyModel`.
- `Exception` → raised, fails the run.
- `Error` (the pydantic model from `acp_sdk.models.errors`) → raised as `ACPError`.

Anything else → attempts `AnyModel.model_validate(next)`, else `TypeError("Invalid yield")`.

All typing is **pydantic v2**, with `ConfigDict(extra="allow")` on `Message`, `MessagePart`, `Metadata`, `Annotations` — so the protocol is forward-compatible with new fields.

## Client

Class: `acp_sdk.client.Client` (`acp_sdk/client/client.py`).

### Construction

```python
async with Client(base_url="http://localhost:8000") as client:
    ...
```

`Client.__init__` accepts either a pre-built `httpx.AsyncClient` (`client=...`) or a long list of httpx kwargs that build one internally. Relevant args:

```python
Client(*, session: Session | None = None,
       client: httpx.AsyncClient | None = None,
       manage_client: bool = True,
       # ... full set of httpx.AsyncClient kwargs:
       auth, params, headers, cookies, timeout, verify, cert,
       http1=True, http2=False, proxy, mounts, follow_redirects=False,
       limits, max_redirects, event_hooks,
       base_url: httpx.URL | str = "",
       transport: httpx.AsyncBaseTransport | None = None,
       trust_env: bool = True)
```

`Client` is an async context manager. Without `__aenter__`, the underlying httpx client is not started.

### Methods

```python
async def ping(*, base_url=None) -> bool

async def agents(*, base_url=None) -> AsyncIterator[AgentManifest]
async def agent(*, name, base_url=None) -> AgentManifest

# Runs
async def run_sync(input: Input, *, agent: AgentName, base_url=None) -> Run
async def run_async(input: Input, *, agent: AgentName, base_url=None) -> Run
async def run_stream(input: Input, *, agent: AgentName, base_url=None) -> AsyncIterator[Event]

async def run_status(*, run_id: RunId, base_url=None) -> Run
async def run_events(*, run_id: RunId, base_url=None) -> AsyncIterator[Event]
async def run_cancel(*, run_id: RunId, base_url=None) -> Run

# Resume
async def run_resume_sync(await_resume, *, run_id, base_url=None) -> Run
async def run_resume_async(await_resume, *, run_id, base_url=None) -> Run
async def run_resume_stream(await_resume, *, run_id, base_url=None) -> AsyncIterator[Event]

# Sessions
def session(session: Session | None = None) -> Self  # spawn a child client bound to a session
async def refresh_session(*, base_url=None, timeout=5000) -> Session
```

`Input` (`acp_sdk/client/types.py`) is `list[Message] | Message | list[MessagePart] | MessagePart | list[str] | str` — the client normalises via `input_to_messages`.

### Streaming

`run_stream` opens an SSE connection (`httpx_sse.aconnect_sse`), parses each `data:` payload with `TypeAdapter(Event).validate_json(...)`, and yields one of the `Event` union types. If an `ErrorEvent` is received, it is raised as `ACPError` mid-stream.

### Cancellation

Client-side: `await client.run_cancel(run_id=...)`. The server stores a `CancelData` marker in `run_cancel_store`. The `Executor._watch_for_cancellation` task picks up the marker and calls `self.task.cancel()` on the agent task, which surfaces inside the agent coroutine as `asyncio.CancelledError`. The executor catches that and emits `RunCancelledEvent` with `RunStatus.CANCELLED`. There is a `RunStatus.CANCELLING` intermediate state visible while the cancel is in flight.

A separately-running streaming client sees `RunCancelledEvent` arrive on its SSE stream — i.e., cancellation is observable by *any* watcher, not just the caller.

## Run lifecycle types

All from `acp_sdk.models.models`. Key types:

### `Run` (the canonical run record)

```python
class Run(BaseModel):
    run_id: UUID = uuid4()
    agent_name: AgentName            # = str
    session_id: UUID | None = None
    status: RunStatus = RunStatus.CREATED
    await_request: AwaitRequest | None = None   # MessageAwaitRequest only, today
    output: list[Message] = []
    error: Error | None = None
    created_at: datetime
    finished_at: datetime | None = None

    def raise_for_status(self) -> "Run": ...
```

### `RunStatus`

```python
class RunStatus(str, Enum):
    CREATED      = "created"
    IN_PROGRESS  = "in-progress"
    AWAITING     = "awaiting"
    CANCELLING   = "cancelling"
    CANCELLED    = "cancelled"
    COMPLETED    = "completed"
    FAILED       = "failed"

    @property
    def is_terminal(self) -> bool   # COMPLETED | FAILED | CANCELLED
```

### `RunMode`

```python
class RunMode(str, Enum):
    SYNC   = "sync"     # POST /runs blocks until terminal
    ASYNC  = "async"    # POST /runs returns 202 + Run record
    STREAM = "stream"   # POST /runs returns SSE stream
```

### Events (the `Event` union)

All event models share a `type: Literal[...]` discriminator. The union is:

```python
Event = Union[
    ErrorEvent,                # type="error",            error: Error
    RunCreatedEvent,           # type="run.created",      run: Run
    RunInProgressEvent,        # type="run.in-progress",  run: Run
    MessageCreatedEvent,       # type="message.created",  message: Message
    ArtifactEvent,             # type="message.part",     part: Artifact (a MessagePart with required name)
    MessagePartEvent,          # type="message.part",     part: MessagePart
    MessageCompletedEvent,     # type="message.completed",message: Message
    RunAwaitingEvent,          # type="run.awaiting",     run: Run
    GenericEvent,              # type="generic",          generic: AnyModel
    RunCancelledEvent,         # type="run.cancelled",    run: Run
    RunFailedEvent,            # type="run.failed",       run: Run
    RunCompletedEvent,         # type="run.completed",    run: Run
]
```

Note `ArtifactEvent.type` and `MessagePartEvent.type` are both `"message.part"` — the union is discriminated by structural validation, not solely the literal. Pydantic accepts whichever matches first; for our purposes, treat them as the same wire kind with an optional `name` field on the part.

### `Message` / `MessagePart`

```python
class MessagePart(BaseModel):
    name: str | None = None
    content_type: str | None = "text/plain"
    content: str | None = None
    content_encoding: Literal["plain", "base64"] | None = "plain"
    content_url: AnyUrl | None = None
    metadata: CitationMetadata | TrajectoryMetadata | None = None  # discriminated on "kind"
    # extra="allow"

class Message(BaseModel):
    role: str = "user"            # "user" or "agent" or "agent/<name>"
    parts: list[MessagePart]
    created_at: datetime
    completed_at: datetime | None
```

`Message` supports `+` concatenation (same role), `str()` (joins all `text/plain` parts), and `.compress()` (merges adjacent plain-text parts).

### `Error` / `ACPError`

```python
class ErrorCode(str, Enum):
    SERVER_ERROR  = "server_error"
    INVALID_INPUT = "invalid_input"
    NOT_FOUND     = "not_found"

class Error(BaseModel):
    code: ErrorCode | str   # str escape hatch for back-compat
    message: str
    data: AnyModel | None = None

class ACPError(Exception):
    error: Error
```

## UDS transport

**acp-sdk 1.0.3 supports Unix domain sockets natively, both server- and client-side.**

### Server side

`Server.run(uds="/path/to/socket")` or `Server.serve(uds="...")` is forwarded directly to `uvicorn.Config(..., uds=..., ...)` (`acp_sdk/server/server.py` lines 78 and 157). Uvicorn binds an `AF_UNIX` listener at that path. Same kwarg also accepts `fd: int | None` for an already-bound socket (useful for systemd socket activation).

Caveat: `Server._register_agent()` does a self-registration POST against the beeai platform with a `location` of `http://<host>:<port>` — meaningless when bound to UDS. Always pass `self_registration=False` (or set env `PRODUCTION_MODE=1`) for UDS deployments.

### Client side

`Client` does not expose a `uds=...` kwarg directly, but it forwards a `transport: httpx.AsyncBaseTransport | None` arg to the underlying `httpx.AsyncClient`. Build the client like:

```python
import httpx
from acp_sdk.client import Client

transport = httpx.AsyncHTTPTransport(uds="/path/to/socket")
async with Client(base_url="http://localhost", transport=transport) as client:
    runs = client.run_stream("hi", agent="my_agent")
```

`base_url` is still required for httpx URL routing; "localhost" is conventional when the actual transport is UDS. Confirmed by inspecting `httpx.AsyncHTTPTransport.__init__` — `uds: str | None = None` is in its signature.

**No design changes needed in Phase 2 for UDS.** WatchdogServer / daemon binding can use `Server.run(uds=...)` directly; client-side code in Smith can construct an httpx transport pointing at the socket and feed it to `Client(transport=...)`.

## Streaming events

Server-side:
- `POST /runs` with `mode=stream` returns a `StreamingResponse(stream_sse(run_data, run_store, 0, ready=ready), media_type="text/event-stream")`.
- `stream_sse()` (`acp_sdk/server/utils.py`) is an async generator that watches the run store, slices new events since the last index, and yields each as `data: <json>\n\n`.
- The underlying mechanism is a `janus.Queue` between the agent coroutine/thread and the asyncio event loop, plus a `Store.watch(key)` async iterator that polls/awaits store updates. `MemoryStore` implements `watch` via in-memory `asyncio.Event`-style notification.

Client-side:
- `Client.run_stream()` returns `AsyncIterator[Event]`. Iteration drives `httpx_sse.aconnect_sse(...).aiter_sse()`, validates each frame against the `Event` union, and yields. `ErrorEvent` is converted to a raised `ACPError`. Stream completes when the SSE response body ends — typically right after `RunCompletedEvent` / `RunFailedEvent` / `RunCancelledEvent`.

The agent itself emits progress simply by yielding values inside its `run()` function — no explicit "progress event" API; the executor maps yields onto events.

## Cancellation flow recap

1. Client: `await client.run_cancel(run_id=...)` → `POST /runs/{run_id}/cancel`.
2. Server: `cancel_run()` writes `CancelData()` to `run_cancel_store[run_id]`, sets `run.status = CANCELLING`, returns 202 with the updated `Run`.
3. Inside the server, `Executor._watch_for_cancellation()` (a background task on `cancel_store.watch(key)`) sees the marker and calls `self.task.cancel()`.
4. The agent task receives `asyncio.CancelledError`. The executor's outer `except asyncio.CancelledError` block sets `RunStatus.CANCELLED`, sets `finished_at`, emits `RunCancelledEvent`.
5. Any open SSE stream sees `RunCancelledEvent` and ends.

`Run.raise_for_status()` raises `asyncio.CancelledError` if status is `CANCELLED` — useful when reusing the same task name pattern client-side.

## Stores (relevant if WatchdogServer needs durable state)

`acp_sdk.server.store.Store` is the abstract base. Provided implementations:
- `MemoryStore(limit=1000, ttl=timedelta(hours=1))` — in-process LRU+TTL with watch support.
- `RedisStore` (requires redis extras).
- `PostgreSQLStore` (requires asyncpg extras).

A `Store.as_store(model=..., prefix=...)` typed view is how the FastAPI app namespaces run/session/cancel/resume records into a single underlying store.

For Smith's per-CLAUDE.md ephemeral processes, `MemoryStore` is the natural default — runs do not need to outlive the daemon. If we later want cross-daemon resumption, swap to `RedisStore`.

## Open questions / gaps

### 1. Self-registration must be disabled

`Server.run()` / `Server.serve()` default `self_registration=True`, which fires a POST to `http://127.0.0.1:8333/api/v1/providers` to register with the beeai platform. For Smith's daemon, this is wrong (and wastes seconds on retries when the platform isn't running). The Phase 2 daemon entry point MUST pass `self_registration=False`, or export `PRODUCTION_MODE=1`. Flag this in the WatchdogServer design.

### 2. `Server` is single-use

`Server.serve()` raises `RuntimeError("The server is already running")` if `self.server` is non-None. Restarting after a clean shutdown requires constructing a fresh `Server()`. WatchdogServer's restart logic must instantiate a new `Server`, not reuse one.

### 3. No graceful-shutdown affordance beyond `server.should_exit = True`

The only public shutdown lever is `server.should_exit = True` (proxied to uvicorn). There is no `await server.stop()` coroutine. WatchdogServer's shutdown path: set `should_exit`, then `await` the task that was running `server.serve()`. This works because `uvicorn.Server.serve()` checks `should_exit` between requests.

### 4. UDS permissions

`uvicorn`'s UDS support creates the socket with whatever umask the process has. If Smith's daemon needs the socket to be readable only by the current user, the daemon needs to chmod the socket post-bind (or set umask pre-`run()`). acp-sdk does not expose a hook for this; it must be done outside the SDK.

### 5. Self-registration touches `os.environ`

When `self_registration=True` and the beeai platform IS reachable, `_register_agent()` rewrites `LLM_MODEL`, `LLM_API_KEY`, `LLM_API_BASE` env vars to dummy values and overrides them with platform-served values. Even with `self_registration=False` this never fires — but worth noting as a footgun if anyone forgets to disable it.

### 6. `Client` lacks a UDS convenience kwarg

The path is `Client(transport=httpx.AsyncHTTPTransport(uds=...))` — not in the `Client.__init__` signature directly. Smith's client wrapper should provide a one-line helper, e.g. `acp_client_for_socket(path: Path) -> Client`, to keep call sites readable.

### 7. `AgentManifest` name collision

`acp_sdk.models.AgentManifest` is a pydantic BaseModel (the wire descriptor for `/agents`). `acp_sdk.server.AgentManifest` is an ABC with a `run` method (what your agent code subclasses). Both are re-exported at their respective package roots. The server one is also aliased to `Agent`. Import paths must be explicit:

```python
from acp_sdk.server import AgentManifest as ServerAgent      # the ABC
from acp_sdk.models  import AgentManifest as AgentManifestDTO # the DTO
```

### 8. No built-in healthcheck beyond `/ping`

`/ping` returns an empty 200. For WatchdogServer's readiness probing, that's sufficient (any 2xx on `/ping` proves the daemon is up).

### 9. Pydantic-v2 only

`pyproject.toml` requires `pydantic>=2.7`. The wire models use v2-only features (`ConfigDict`, `SkipJsonSchema`, `model_validate`, `model_dump_json`).

### 10. `Context.shutdown()` is private-ish

`Context` exposes `yield_sync`, `yield_async`, `shutdown`. `shutdown` is only safe to call from the executor (it shuts down the janus queues). Agent code should never call it.

## References

All paths are inside the installed venv at `/Users/lukas.rieger/StudioProjects/smith-agent-acp/.venv/lib/python3.12/site-packages/`:

- `acp_sdk/__init__.py`
- `acp_sdk/version.py`
- `acp_sdk/server/__init__.py`
- `acp_sdk/server/server.py` (Server class, serve/run, UDS knob at line 78/219)
- `acp_sdk/server/app.py` (FastAPI app + HTTP endpoint surface)
- `acp_sdk/server/agent.py` (AgentManifest ABC + `agent` decorator)
- `acp_sdk/server/context.py` (Context, janus queues)
- `acp_sdk/server/executor.py` (yield-to-event mapping, cancellation)
- `acp_sdk/server/types.py` (RunYield, RunYieldResume)
- `acp_sdk/server/utils.py` (stream_sse, encode_sse)
- `acp_sdk/server/store/__init__.py` (Store + impls)
- `acp_sdk/client/__init__.py`
- `acp_sdk/client/client.py` (Client class)
- `acp_sdk/client/types.py` (Input alias)
- `acp_sdk/client/utils.py` (input_to_messages)
- `acp_sdk/models/models.py` (Run, RunMode, RunStatus, Message, Event union, AgentManifest DTO, Session)
- `acp_sdk/models/types.py` (AgentName, RunId, SessionId aliases)
- `acp_sdk/models/schemas.py` (Request/Response DTOs)
- `acp_sdk/models/errors.py` (Error, ErrorCode, ACPError)
