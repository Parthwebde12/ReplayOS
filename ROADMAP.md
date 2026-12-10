# ReplayOS Roadmap

Status of each phase should be updated as work lands. Phases are sequential; do not start a phase's features before the previous phase's exit criteria are met.

## Phase 0 — MVP Vertical Slice (current)

Goal: validate the trace schema end to end before building anything on top of it.

- Repo scaffolding, tooling (`uv`, `pnpm`, CI skeleton), license.
- Pydantic trace/event schemas with `schema_version`, ordering, idempotency, size limits.
- SQLite storage + Alembic migrations.
- Collector ingestion endpoint with validation and redaction.
- Python SDK: record model calls, tool calls, errors.
- CLI: `replayos serve`, `traces list`, `traces show`, `traces delete`.

**Exit criteria:** a real coding-agent run is recorded via the Python SDK, stored, redacted, and viewable via the CLI, with tests covering schema validation, idempotent ingestion, and redaction.

### Phase 0 Commit Plan

Work **one commit per agent task** to keep context small. Each commit must leave `uv run pytest`, `uv run ruff check .`, and `uv run mypy .` passing. After finishing a commit, the agent stops, reports (per AGENTS.md), and waits. Start the next commit in a fresh task with:

> Read AGENTS.md and docs/ROADMAP.md. Commits 1 to N-1 of the Phase 0 Commit Plan are done. Do commit N only, then stop.

Check items off as they land.

#### A. Scaffolding

- [x] **01 `chore: initialize repository`**: `.gitignore` (local DBs, `.env`, caches, traces), `LICENSE` (Apache-2.0), minimal `README.md` with name, tagline, and placeholder quickstart.
- [ ] **02 `chore: set up python workspace`**: root `pyproject.toml` with uv workspace, `packages/` directories with empty package skeletons (`core`, `storage`, `collector`, `sdk-python`, `cli`). `uv sync` works.
- [ ] **03 `chore: add lint, type check, and test tooling`**: ruff, mypy (strict for `core`), pytest config, one trivial passing test per package.
- [ ] **04 `ci: add github actions workflow`**: runs `ruff`, `mypy`, `pytest` on push and PR.

#### B. Schema (`packages/core`)

- [ ] **05 `feat(core): add base event model`**: `schema_version`, `event_id`, `trace_id`, `span_id`, `parent_span_id`, `sequence`, UTC timestamp, `event_type`. Tests: valid and invalid fields, naive datetimes rejected.
- [ ] **06 `feat(core): add event payload types`**: `model_call`, `model_response`, `tool_call`, `tool_result`, `error` as a discriminated union. Tests per type.
- [ ] **07 `feat(core): add trace model and version check`**: `Trace` model, reject unknown newer `schema_version` with a clear error. Tests.
- [ ] **08 `feat(core): add size limits and truncation`**: per-event limit, `truncated: true` marker, original size recorded. Tests for under, at, and over the limit.

#### C. Redaction (`packages/core/redaction`)

- [ ] **09 `feat(core): add redaction engine skeleton`**: rule interface, `[REDACTED:<type>]` replacement, recursive walk over dicts, lists, and strings. Tests with a dummy rule.
- [ ] **10 `feat(core): add secret format rules`**: AWS keys, GitHub tokens, OpenAI/Anthropic-style keys, JWTs, private key blocks. Positive and negative fixtures.
- [ ] **11 `feat(core): add header and key-name rules`**: `Authorization` and cookie headers, secret-like key names (`password`, `token`, `secret`, `api_key`). Fixtures.
- [ ] **12 `feat(core): add user-defined redaction patterns`**: load custom regexes from config, validate them, fail safely on bad patterns. Tests.
- [ ] **13 `feat(core): apply redaction to events`**: `redact_event()` helper that never logs raw values. Tests that confirm no raw secret survives or appears in logs.

#### D. Storage (`packages/storage`)

- [ ] **14 `feat(storage): add database models and session setup`**: SQLAlchemy models for traces and events, SQLite default, `REPLAYOS_DATABASE_URL` support.
- [ ] **15 `feat(storage): add alembic and initial migration`**: migration creates tables and indexes (`trace_id`, `sequence`, unique `event_id`). Test that `upgrade head` works on an empty DB.
- [ ] **16 `feat(storage): add idempotent event insert`**: duplicate `event_id` ignored, not an error. Tests.
- [ ] **17 `feat(storage): add trace queries`**: list traces, get trace with events ordered by `sequence`, delete trace with its events. Tests for ordering and cascade delete.

#### E. Collector (`packages/collector`)

- [ ] **18 `feat(collector): add app skeleton and health endpoint`**: FastAPI app factory, `GET /health`, config loading. Test via test client.
- [ ] **19 `feat(collector): add token auth`**: generate token on first run, store with mode `0600`, require it on all routes except health. Tests for missing, wrong, and valid tokens.
- [ ] **20 `feat(collector): add host validation and cors allowlist`**: reject unexpected `Host` headers, strict CORS. Tests.
- [ ] **21 `feat(collector): add event ingestion endpoint`**: `POST /v1/events` (single and batch), Pydantic validation, authoritative redaction before persistence, size limits. Tests for validation errors, redaction, and idempotency.
- [ ] **22 `feat(collector): add trace read and delete endpoints`**: `GET /v1/traces`, `GET /v1/traces/{id}`, `DELETE /v1/traces/{id}`. Tests.

#### F. Python SDK (`packages/sdk-python`)

- [ ] **23 `feat(sdk): add trace and event recording`**: start a trace, record model calls, tool calls, results, errors, with client-generated `event_id` and monotonic `sequence`. Tests with a fake transport.
- [ ] **24 `feat(sdk): add http transport with batching`**: send batches to the collector using the token. Tests against the collector's in-process test client.
- [ ] **25 `feat(sdk): add best-effort redaction and failure safety`**: client-side redaction, and collector failures never crash the host agent. Tests that simulate an unreachable collector.

#### G. CLI (`packages/cli`)

- [ ] **26 `feat(cli): add replayos serve`**: starts the collector on `127.0.0.1`, prints a warning if bound elsewhere. Test.
- [ ] **27 `feat(cli): add traces list and show`**: readable output for traces and ordered events. Tests.
- [ ] **28 `feat(cli): add traces delete`**: confirmation prompt, `--yes` to skip. Tests.

#### H. End to end

- [ ] **29 `docs(examples): add simulated agent run`**: example script using the SDK with a fake model and fake tools (no real network or tool execution).
- [ ] **30 `test: add end-to-end redaction test`**: record via SDK, ingest, store, show via CLI, and assert the planted fake secret is redacted at every stage.
- [ ] **31 `docs: add quickstart and phase 0 notes`**: update `README.md` quickstart and document known limitations. Mark Phase 0 exit criteria as met.

## Phase 1 — Foundation Hardening

- Auth token, localhost binding, Host/CORS protections.
- Schema export to JSON Schema; generated TypeScript types.
- OTLP (HTTP/JSON) ingestion adapter.
- File-change tracking (git-based and hash-based fallback, deny-list).
- Optional PostgreSQL backend and `docker compose` setup.
- Retention commands (`prune`, size cap).

## Phase 2 — Dashboard

- Execution list and detail views.
- Interactive timeline.
- Prompt, response, tool call, and error inspection.
- Repeated-call and loop detection indicators.
- File-change viewer.
- Safe rendering of untrusted content (escaping, sanitized markdown).

## Phase 3 — Replay and Comparison

- Replay `inspect` mode, then `mock` mode with divergence reporting.
- Replay `live` mode behind approval, allowlist, and dry-run.
- Run comparison via tool-call sequence alignment, with output, error, and file-diff comparison.

## Phase 4 — Integrations

- Read-only MCP server (untrusted-content labeling).
- TypeScript SDK.
- Initial AI coding-agent integrations.
- SDK documentation.

## Phase 5 — Open Source Readiness

- Full automated test coverage of critical paths, GitHub Actions CI.
- Docker-based setup, installation and contribution guides.
- Architecture and security documentation, ADRs.
- Public demo and name/trademark check.