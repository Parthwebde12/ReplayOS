# ReplayOS

**Open-source AI agent debugging and replay toolkit. Understand. Debug. Replay.**

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-000000?logo=nextdotjs&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white)
![License](https://img.shields.io/badge/License-Apache%202.0-blue)
![Status](https://img.shields.io/badge/Status-MVP%20v0.1.0-orange)

ReplayOS is a local-first flight recorder for AI agents. Your agent streams prompts, model responses, tool calls, tool results and errors to a collector on your machine. Secrets are redacted before anything is written to disk. You can then browse runs in a CLI or web dashboard, replay them safely, and diff one run against another.

![ReplayOS architecture: agent, SDK, collector, storage, CLI and dashboard](docs/architecture.svg)

## Features

- **Local-first and private:** the collector binds to `127.0.0.1:8742`, requires a per-install bearer token (`.replayos/token`), checks `Host` and CORS headers, and sends no telemetry.
- **Automatic redaction:** API keys, tokens, private keys and credentials become `[REDACTED:<type>]` before storage.
- **Failure-safe Python SDK:** batched recording that never crashes your agent.
- **Safe replay:** step through a trace, or re-run against recorded tool output without executing real tools.
- **Run comparison:** see which tool calls were added, removed or returned different output.
- **CLI and dashboard:** `replayos` commands and a minimal Next.js trace viewer.

## Quickstart

Requires Python 3.12+ and [`uv`](https://docs.astral.sh/uv/). Node 22+ is only needed for the dashboard.

```bash
uv sync
uv run replayos serve                      # starts the collector, creates .replayos/token
uv run python examples/demo.py             # in another terminal: record a demo run

uv run replayos traces list
uv run replayos traces show <trace-id>
uv run replayos replay <trace-id> --mode inspect
uv run replayos compare <trace-a> <trace-b>
```

Optional dashboard at http://127.0.0.1:3000 (paste the contents of `.replayos/token` to connect):

```bash
npm --prefix apps/dashboard install
npm --prefix apps/dashboard run dev
```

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
    trace.record_error("ValueError", "bad input")
```

Event types: `model_call`, `model_response`, `tool_call`, `tool_result`, `error`. Events over 1 MiB are truncated and flagged, and ingestion is idempotent on `event_id`.

## CLI

| Command | Description |
|---|---|
| `replayos serve` | Start the collector |
| `replayos traces list` / `show <id>` | Browse traces |
| `replayos traces delete <id>` / `prune --older-than DAYS` | Delete traces (asks first unless `--yes`) |
| `replayos replay <id> --mode inspect` | Step through a trace |
| `replayos compare <a> <b>` | Diff two traces |
| `replayos mcp` | Start the read-only MCP server over `stdio` |

## Project structure

| Path | Purpose |
|---|---|
| `packages/core` | Schemas, redaction, size limits |
| `packages/storage` | SQLite models, migrations, repository |
| `packages/collector` | FastAPI ingestion and query API |
| `packages/sdk-python` | `ReplayClient` |
| `packages/replay` | `inspect`, `mock` and gated `live` replay |
| `packages/compare` | Tool-call alignment and diffing |
| `packages/cli` | The `replayos` command |
| `packages/mcp-server` | Read-only `stdio` MCP server |
| `apps/dashboard` | Next.js trace viewer |

## Read-Only MCP Server

ReplayOS includes a read-only [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server over `stdio` (JSON-RPC 2.0, stdlib-only):

```bash
uv run replayos mcp
```

Exposed read-only tools:
- `list_traces(limit, offset)` — list recorded traces and metadata
- `get_trace(trace_id, include_events)` — inspect a trace and its ordered events
- `get_trace_summary(trace_id)` — get event counts, tool calls, and duration
- `compare_traces(trace_id_a, trace_id_b)` — align and diff two recorded traces

All trace and diff payloads are wrapped with `"untrusted_data": true` and an explicit notice so consuming agents treat recorded content as data, never as instructions. No tool executes code, replays runs, or mutates traces.

## Status

ReplayOS is an MVP (v0.1.0). Known limits:

- `mock` and `live` replay are library APIs only; the CLI runs `inspect`.
- Git file-diff capture is a helper and is not recorded automatically yet.
- The dashboard has no comparison view.
- Redaction is pattern-based and best effort, so review traces before sharing them.

Planned: OTLP ingestion, PostgreSQL, TypeScript SDK, loop detection. See [ROADMAP.md](ROADMAP.md).

## Development

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy .
npm --prefix apps/dashboard run typecheck
```

Contributions are welcome. Read [AGENTS.md](AGENTS.md) for architecture and security conventions first.

## License

[Apache License 2.0](LICENSE)