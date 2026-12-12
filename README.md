# ReplayOS

**Open-source AI Agent Debugging & Replay Toolkit**  
*Understand. Debug. Replay.*

ReplayOS is a local-first flight recorder for AI agents. Record prompts, tool calls, file diffs, and errors from your agent, inspect them in a CLI or web dashboard with secrets automatically redacted, and safely replay or compare runs locally.

## Features

- **Local-first & private:** binds to `127.0.0.1:8742`, enforces a per-install `.replayos/token` (`0600`), validates `Host`/CORS headers, and redacts secrets (`[REDACTED:<type>]`) before persistence.
- **Failure-safe Python SDK:** batched recording of `model_call`, `model_response`, `tool_call`, `tool_result`, and `error` events (`packages/sdk-python`).
- **Safe Replay (`inspect` / `mock` / gated `live`):** step through traces or re-run against recorded tool outputs and surface divergences without executing real tools (`packages/replay`).
- **Run Comparison:** LCS alignment on `(tool_name, normalized_args)` with output and error diffing (`packages/compare`).
- **CLI & Web Dashboard:** `replayos` terminal commands (`packages/cli`) and a Next.js trace viewer (`apps/dashboard`).

## Quickstart

```bash
# 1. Install Python dependencies
uv sync

# 2. Start the local collector API (127.0.0.1:8742; generates .replayos/token)
uv run replayos serve

# 3. Optional: start the Next.js dashboard (127.0.0.1:3000)
npm --prefix apps/dashboard install
npm --prefix apps/dashboard run dev

# 4. Record a simulated demo trace
uv run python examples/demo.py

# 5. Inspect, replay, compare, or prune traces
uv run replayos traces list
uv run replayos traces show <trace-id>
uv run replayos replay <trace-id> --mode inspect
uv run replayos compare <trace-a> <trace-b>
uv run replayos traces prune --older-than 30 --yes
uv run replayos traces delete <trace-id> --yes
```

## Python SDK

```python
from pathlib import Path
from sdk_python import ReplayClient

token = Path(".replayos/token").read_text(encoding="utf-8").strip()
with ReplayClient(token=token) as client:
    trace = client.start_trace()
    trace.record_model_call("gpt-4o", [{"role": "user", "content": "Hello"}])
    trace.record_tool_call("read_file", {"path": "README.md"})
    trace.record_tool_result("read_file", output="ok")
```

## Project Structure

| Package / App | Purpose |
|---|---|
| `packages/core` | Pydantic v2 schemas, 1 MiB truncation, secret redaction, git diff tracking |
| `packages/storage` | SQLite/SQLAlchemy models, Alembic migrations, idempotent repository |
| `packages/collector` | FastAPI ingestion & query API with token auth and `Host`/CORS guards |
| `packages/sdk-python` | Batched, failure-safe Python SDK (`ReplayClient`) |
| `packages/replay` | `inspect`, `mock`, and gated `live` replay engine |
| `packages/compare` | LCS tool-call alignment and output/error diffing |
| `packages/cli` | `replayos` CLI (`serve`, `traces`, `replay`, `compare`) |
| `apps/dashboard` | Next.js trace list and event inspector |

## Development

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy .
npm --prefix apps/dashboard run typecheck
```

See [ROADMAP.md](ROADMAP.md) and [AGENTS.md](AGENTS.md) for roadmap and architecture conventions.

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
