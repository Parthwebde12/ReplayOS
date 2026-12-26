<p align="center">
  <img src="docs/logo.svg" alt="ReplayOS" width="320" />
</p>

<p align="center">
  <strong>Open-source AI agent debugging and replay toolkit.</strong><br/>
  Understand. Debug. Replay.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white" alt="TypeScript" />
  <img src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Next.js-000000?logo=nextdotjs&logoColor=white" alt="Next.js" />
  <img src="https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white" alt="SQLite" />
  <img src="https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white" alt="Pydantic" />
  <img src="https://img.shields.io/badge/License-Apache%202.0-blue" alt="License" />
  <img src="https://img.shields.io/badge/Status-MVP%20v0.1.0-orange" alt="Status" />
</p>

<p align="center">
  <a href="#getting-started">Getting Started</a> ·
  <a href="https://replayosv2.vercel.app/">Live Demo</a> ·
  <a href="#replay-modes">Replay Modes</a> ·
  <a href="#security--privacy">Security</a> ·
  <a href="#python-sdk">SDK</a> ·
  <a href="#command-line-interface">CLI</a> ·
  <a href="#system-architecture">Architecture</a>
</p>

ReplayOS is a **local-first flight recorder for AI agents**. Your agent streams prompts, model responses, tool calls, tool results, and errors to a collector on your machine. Secrets are automatically redacted before anything is written to disk. You can then inspect runs in the CLI or web dashboard, replay them safely, and diff one run against another.

<p align="center">
  <img src="docs/replay-flow.svg" alt="ReplayOS animated trace pipeline" width="100%" />
</p>

## Live Demo & Recording

<!-- To play inline on GitHub, replace "docs/demo.mp4" with your GitHub user-attachments URL -->
<p align="center">
  <video src="docs/demo.mp4" controls muted playsinline width="640">
    <a href="docs/demo.mp4">Watch the ReplayOS demo video</a>
  </video>
</p>

## Why ReplayOS?

Debugging AI agents is hard when tool calls, prompts, and failures disappear in terminal logs. ReplayOS gives you:

- **Full visibility:** every prompt, model response, tool call, tool result, and error recorded in order.
- **Privacy by default:** binds only to `127.0.0.1:8742`, requires a per-install token (`.replayos/token`), checks `Host`/CORS headers, and sends zero telemetry.
- **Automatic redaction:** API keys, tokens, private keys, and credentials become `[REDACTED:<type>]` before storage.
- **Safe replay:** step through recorded traces (`inspect`) or re-run against recorded tool outputs (`mock`) without executing real tools.
- **Run comparison:** align two runs and see which tool calls were added, removed, or returned different outputs.
- **Failure-safe SDK:** batched recording that never crashes your agent.

## Getting Started

**Prerequisites:** Python 3.12+ and [`uv`](https://docs.astral.sh/uv/). Node 22+ is only needed for the optional dashboard.

### 1. Install and start the collector

```bash
uv sync
uv run replayos serve
```

This starts the local collector on `http://127.0.0.1:8742` and generates your local bearer token at `.replayos/token`.

### 2. Record a demo run

In a second terminal:

```bash
uv run python examples/demo.py
```

### 3. Inspect and replay the trace

```bash
uv run replayos traces list
uv run replayos traces show <trace-id>
uv run replayos replay <trace-id> --mode inspect
uv run replayos compare <trace-a> <trace-b>
```

### 4. Open the dashboard (optional)

In another terminal:

```bash
npm --prefix apps/dashboard install
npm --prefix apps/dashboard run dev
```

Open **http://127.0.0.1:3000** and paste the contents of `.replayos/token` when prompted.

## Python SDK

```python
from pathlib import Path
from sdk_python import ReplayClient

token = Path(".replayos/token").read_text(encoding="utf-8").strip()

with ReplayClient(token=token) as client:
    trace = client.start_trace()
    trace.record_model_call("gpt-4o", [{"role": "user", "content": "Fix the bug"}])
    trace.record_tool_call("read_file", {"path": "app.py"})
    trace.record_tool_result("read_file", output="...", duration_ms=3)
    trace.record_model_response("gpt-4o", content="Fixed the bug.")
```

- **Event types:** `model_call`, `model_response`, `tool_call`, `tool_result`, `error`
- Events over 1 MiB are truncated and flagged (`truncated: true`).
- Ingestion is idempotent on `event_id`.

## Command Line Interface

| Command | Description |
|---|---|
| `replayos serve` | Start the local collector |
| `replayos traces list` | List recorded traces |
| `replayos traces show <id>` | Show a trace and its ordered events |
| `replayos traces delete <id>` | Delete a trace (asks first unless `--yes`) |
| `replayos traces prune --older-than DAYS` | Delete traces older than `DAYS` |
| `replayos replay <id> --mode inspect` | Step through a trace (read-only) |
| `replayos compare <a> <b>` | Diff two traces |
| `replayos mcp` | Start the read-only MCP server over `stdio` |

## Read-Only MCP Server

ReplayOS includes a read-only [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server over `stdio` (JSON-RPC 2.0, stdlib-only):

```bash
uv run replayos mcp
```

| Tool | Description |
|---|---|
| `list_traces(limit, offset)` | List recorded traces and metadata |
| `get_trace(trace_id, include_events)` | Inspect a trace and its ordered events |
| `get_trace_summary(trace_id)` | Get event counts, tool calls, and duration |
| `compare_traces(trace_id_a, trace_id_b)` | Align and diff two recorded traces |

All payloads are wrapped with `"untrusted_data": true` so consuming agents treat recorded content as data, never as instructions. No tool executes code, replays runs, or modifies traces.

## Replay Modes

ReplayOS supports three explicit replay modes so recorded tool calls are never executed accidentally:

| Mode | Executes Tools? | Description |
|---|---|---|
| `inspect` *(default)* | No | Read-only step-through of a recorded trace. |
| `mock` | No | Re-runs agent logic against recorded tool outputs. Mismatched tool calls are flagged as divergences instead of calling real tools. |
| `live` | Yes (gated) | Requires explicit per-run user approval, a tool allowlist, and a dry-run preview. Never enabled by default or via MCP. |

> **Note:** Because LLM outputs are non-deterministic, replays are *reproducible against recorded inputs*, not bit-identical.

## Security & Privacy

Local-first is a core design constraint:

- **Loopback-only by default:** collector binds to `127.0.0.1:8742` and sends zero telemetry.
- **Per-install bearer token:** generated on first run at `.replayos/token` (`0600` permissions) and required on every request.
- **Hardened HTTP boundary:** validates the `Host` header (DNS rebinding protection) and enforces a strict CORS allowlist for the dashboard origin.
- **Double-layer redaction:** runs in both the SDK (best effort) and collector (authoritative) before storage. Known secrets become `[REDACTED:<type>]`.
- **Untrusted data handling:** trace content is validated with Pydantic, escaped in the dashboard, and wrapped with `"untrusted_data": true` in the read-only MCP server.

See [SECURITY.md](SECURITY.md) for the full security policy.

## System Architecture

![ReplayOS architecture: agent, SDK, collector, storage, CLI and dashboard](docs/architecture.svg)

## Repository Layout

| Path | Purpose |
|---|---|
| `packages/core` | Schemas, redaction, size limits |
| `packages/storage` | SQLite models, migrations, repository |
| `packages/collector` | FastAPI ingestion and query API |
| `packages/sdk-python` | `ReplayClient` |
| `packages/replay` | `inspect`, `mock`, and gated `live` replay |
| `packages/compare` | Tool-call alignment and diffing |
| `packages/cli` | The `replayos` CLI |
| `packages/mcp-server` | Read-only `stdio` MCP server |
| `apps/dashboard` | Next.js trace viewer |

## Status & Known Limits

ReplayOS is an MVP (`v0.1.0`):

- `mock` and `live` replay are library APIs only; the CLI runs `inspect`.
- Git file-diff capture is a helper and is not recorded automatically yet.
- The dashboard does not include a comparison view yet.
- Redaction is pattern-based and best effort — review traces before sharing them.

Planned: OTLP ingestion, PostgreSQL support, TypeScript SDK, and loop detection. See [ROADMAP.md](ROADMAP.md).

## Development & Contributing

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy .
npm --prefix apps/dashboard run typecheck
```

Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md) for architecture, testing, and security conventions.

- **Security policy:** [SECURITY.md](SECURITY.md)
- **Roadmap:** [ROADMAP.md](ROADMAP.md)
- **Architecture & contributor guide:** [AGENTS.md](AGENTS.md)

## License

[Apache License 2.0](LICENSE)
