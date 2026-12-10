# AGENTS.md — ReplayOS

**ReplayOS — Open-source AI Agent Debugging & Replay Toolkit**
*Understand. Debug. Replay.*

ReplayOS helps developers record, inspect, debug, compare, and safely replay AI agent executions locally. The initial focus is AI coding agents, and the architecture is framework-independent so it can expand to other kinds of agents later.

Repository: `replayos` · CLI: `replayos`

Roadmap and phases live in [`docs/ROADMAP.md`](docs/ROADMAP.md). Read this file fully before changing anything.

> Commands below are the **target conventions**. If a command does not exist yet because the scaffolding isn't built, create it as part of the task and update this file. Do not assume any feature is implemented; inspect the repo first.

## Stack

| Area | Choice |
|---|---|
| Backend / trace processing | Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy + Alembic |
| Database | **SQLite by default** (zero setup, local-first). PostgreSQL (JSONB) optional for shared/team setups via `REPLAYOS_DATABASE_URL` |
| Dashboard | Next.js, React, TypeScript, Tailwind CSS |
| SDKs | Python first; TypeScript SDK after the Python SDK and schema are stable |
| Tracing | Own span/event model, with OTLP ingestion adapter (see Key Decisions) |
| Tooling | `uv` (Python), `pnpm` (JS/TS), Docker, GitHub Actions |

## Commands

```bash
# Backend (from repo root)
uv sync                          # install deps
uv run pytest                    # tests
uv run ruff check . && uv run ruff format --check .
uv run mypy .                    # type check
uv run alembic upgrade head      # apply migrations
uv run alembic revision --autogenerate -m "msg"   # new migration
uv run replayos serve          # start API (127.0.0.1 only)

# Frontend / TS SDK
pnpm install
pnpm test
pnpm lint
pnpm typecheck
pnpm dev                         # dashboard dev server

# Full stack
docker compose up                # API + dashboard (+ optional Postgres profile)

# Schema generation (after changing Pydantic models)
uv run replayos schema export  # writes JSON Schema; then: pnpm gen:types
```

## Repository Layout (target)

```
packages/
  core/            # Pydantic schemas, redaction, shared logic (no I/O frameworks)
  collector/       # ingestion API (FastAPI)
  storage/         # models, migrations, queries
  replay/          # replay engine
  compare/         # comparison engine
  sdk-python/
  sdk-typescript/
  cli/
  mcp-server/
apps/
  dashboard/       # Next.js
docs/              # ROADMAP.md, architecture, security, schema docs
```

Modules depend only "downward" on `core`. No module imports another module's internals; use public interfaces.

## Key Decisions

Follow these. Changing one requires an ADR in `docs/adr/` and user approval.

**Schema source of truth.** Pydantic models in `packages/core` define the trace schema. JSON Schema is generated from them and TypeScript types are generated from that. Never hand-edit generated types, and never let the SDKs define their own divergent shapes.

**Schema and event contract.**
- Every event carries `schema_version`, `event_id` (client-generated UUID), `trace_id`, `span_id`, `parent_span_id`, `sequence` (monotonic per trace), and a UTC timestamp.
- Ingestion is **idempotent** on `event_id`; duplicates are ignored, not errors.
- Ordering is by `sequence`, not arrival time or wall clock.
- Unknown newer `schema_version` is rejected with a clear error; older versions are migrated on read.
- Size limits are enforced at the collector (default: 1 MB per event, 50 MB per trace, configurable). Oversized payloads are truncated with an explicit `truncated: true` marker and original size recorded, not silently dropped.

**OpenTelemetry.** The internal model is span-based and aligned with the OTel GenAI semantic conventions where they exist. The collector accepts OTLP (HTTP/JSON) through an adapter that maps into the internal schema. Full OTel SDK dependency is not required to use ReplayOS.

**Replay modes.** Replay has exactly three modes; every replay API, CLI flag, and UI control must name one explicitly:
1. `inspect` — read-only stepping through a recorded trace. No execution. Default.
2. `mock` — re-run agent logic against **recorded** tool responses. No real tools, no network except the model provider if the user opted in. Mismatched tool calls (different name/args than recorded) are surfaced as divergences, never auto-resolved by calling the real tool.
3. `live` — real tool execution. Requires explicit per-run user approval, an allowlist of tools, and a dry-run preview. Never enabled by config default, env var alone, or MCP.

Model non-determinism: replays are "reproducible against recorded inputs," not bit-identical. Document this in the UI and docs.

**File-change tracking.** Mechanism: before/after snapshots taken at the agent's tool-call boundaries, stored as diffs. Use `git` when the project is a repo (respecting `.gitignore`); fall back to a hash-based snapshot of an explicit include list for non-git projects. Binary files are recorded as metadata only (path, size, hash). Files matching the redaction deny-list (`.env*`, `*.pem`, `*.key`, `id_*`, credentials files, configurable) are recorded as "changed, content withheld."

**Run comparison.** Runs are aligned at the **tool-call sequence** level (LCS-style alignment on `(tool_name, normalized_args)`), then compared on outputs, errors, and file diffs. Diverged regions are shown as insert/delete/modify blocks. Do not attempt token-level prompt diffing in v1.

**Retention.** Local traces are kept until deleted. Provide `replayos traces delete`, `replayos traces prune --older-than`, and a configurable max-size cap with a warning. Deletion must remove associated file snapshots.

## Security and Privacy

Local-first is a hard requirement, not a preference.

**Network and access**
- The API binds to `127.0.0.1` by default. Binding elsewhere requires an explicit flag and prints a warning.
- Every request requires a per-install token (generated on first run, stored with file mode `0600`).
- Validate the `Host` header (defends against DNS rebinding), and use a strict CORS allowlist limited to the dashboard origin.
- No telemetry or outbound network calls by default.

**Redaction**
- Redaction runs in the **SDK (best effort) and again in the collector (authoritative)**, always before persistence.
- Rule set lives in `packages/core/redaction`: known key formats (AWS, GitHub, OpenAI/Anthropic-style keys, JWTs, private key blocks), `Authorization`/cookie headers, high-entropy strings near secret-like keys, and user-defined patterns.
- Redacted values are replaced with `[REDACTED:<type>]`. Raw values are never logged.
- Redaction has its own test suite with positive and negative fixtures. Any change to redaction requires added tests.

**Untrusted data**
- Imported traces, prompts, tool outputs, and file contents are untrusted. Validate with Pydantic; never `eval`, shell-interpolate, or deserialize unsafely.
- The dashboard must escape all trace content. Render code and logs as text; never use `dangerouslySetInnerHTML` on trace data. Sanitize any markdown rendering.
- The **MCP server is read-only** and returns trace content wrapped and labeled as untrusted data, since it feeds content back into agents (prompt-injection channel). It exposes no tool that executes, replays live, deletes, or modifies traces.

**Replay safety**
- Never execute recorded tool calls automatically. See replay modes above.
- Tests must never perform real tool execution or network calls; use fakes.

## Agent Workflow

**Before changing code**
1. Read this file. Inspect repo structure and existing code.
2. Identify reusable code and existing patterns.
3. Post a short plan **before** any "major" change.

**A change is "major" if it:** adds a dependency, changes the schema or a migration, crosses module boundaries, touches redaction, replay, auth, or the MCP server, or changes a public API/CLI/SDK interface.

**While working**
- One feature at a time, in small increments. Do not generate the whole application in one step.
- No new dependency without a one-line justification (what it does, why not stdlib/existing deps, license, maintenance status).
- Run relevant tests after each change; fix regressions before moving on.
- Handle errors explicitly. No bare `except`, no swallowed errors.
- Use migrations for every schema change. Never edit applied migrations.

**Boundaries (never do)**
- Never read, print, or commit `.env` files, keys, tokens, or local databases.
- Never hardcode secrets or credentials.
- Never run destructive commands (`rm -rf`, `git reset --hard`, `git push --force`, dropping databases) without explicit user approval.
- Never overwrite existing work without inspecting it first.
- Never commit generated files (build output, generated types if gitignored, local DBs, trace data).
- Never execute recorded tool calls, even in tests.

## Definition of Done

A task is done only when all of these hold:
- [ ] Tests added/updated and passing (`pytest` / `pnpm test`)
- [ ] Lint, format, and type checks clean (`ruff`, `mypy`, `pnpm lint`, `pnpm typecheck`)
- [ ] Migration included and tested if the schema changed
- [ ] Generated schema/types regenerated if Pydantic models changed
- [ ] Docs updated if behavior, architecture, or interfaces changed
- [ ] Security rules above still hold (redaction, untrusted data, replay safety)

**Final report for each task:** what was implemented, key files changed, tests run with results, known limitations, and the suggested next task.

## Code Conventions

- Python for backend and trace processing; TypeScript for dashboard and SDKs.
- Pydantic for all request and event validation.
- Python: type hints everywhere, `ruff` formatting, `snake_case`. TypeScript: strict mode, no `any` without a comment, `camelCase`/`PascalCase`.
- Prefer small reusable services/components. Keep APIs documented (OpenAPI descriptions, docstrings on public functions).
- Maintainable code over clever code.

## Git and Collaboration

- Feature branches for anything substantial; small, reviewable commits.
- Commit messages follow Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`), imperative mood, scope optional (`feat(collector): ...`).
- PRs include: summary, motivation, test evidence, and notes on security/privacy impact when relevant.
- Update documentation in the same PR as the behavior change.

## Project Principles

1. Open source first (license: Apache-2.0; confirm before first release).
2. Local-first and privacy-focused.
3. Framework-independent architecture.
4. Reproducible debugging.
5. Safe execution and replay.
6. Clear documentation.
7. Maintainable code over unnecessary complexity.

## Current Focus

See `docs/ROADMAP.md` for the active phase. Current target: **MVP vertical slice**. The Python SDK records a run, the collector stores it, and the CLI lists and shows it. Do not build the dashboard, replay, comparison, or MCP server until the schema has been validated by this slice.