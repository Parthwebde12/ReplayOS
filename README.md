# ReplayOS

**Open-source AI Agent Debugging & Replay Toolkit**  
*Understand. Debug. Replay.*

ReplayOS helps developers record, inspect, debug, compare, and safely replay AI agent executions locally.

> **Status:** Early scaffolding (Phase 0 — MVP Vertical Slice). See [ROADMAP.md](ROADMAP.md) for current progress and [AGENTS.md](AGENTS.md) for architecture and workflow conventions.

## Quickstart

```bash
# Install dependencies
uv sync

# Start the local collector API (127.0.0.1:8742)
uv run replayos serve

# List, inspect, or delete recorded traces
uv run replayos traces list
uv run replayos traces show <trace-id>
uv run replayos traces delete <trace-id> --yes
```

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
