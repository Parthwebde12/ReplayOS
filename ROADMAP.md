# ReplayOS Roadmap

Phases are sequential; complete a phase's exit criteria before starting the next.

## Phase 0 — MVP Vertical Slice (current)

**Goal:** validate the trace schema end-to-end (SDK -> collector + redaction -> SQLite -> CLI).  
**Exit criteria:** a simulated coding-agent run is recorded via the Python SDK, redacted, stored, and viewable via the CLI, with tests covering schema validation, idempotency, and redaction.

Work **one commit per task** (leaving `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy .` passing), then stop and report.

- [x] **01 `chore: initialize repository`**: `.gitignore`, `LICENSE` (Apache-2.0), `README.md`.
- [x] **02 `chore: set up python workspace`**: `uv` workspace, package skeletons (`core`, `storage`, `collector`, `sdk-python`, `cli`), `uv sync`.
- [x] **03 `chore: add lint, type check, and test tooling`**: `ruff`, `mypy` (strict for `core`), `pytest` config, smoke tests.
- [ ] **04 `ci: add github actions workflow`**: run `ruff`, `mypy`, and `pytest` on push and PR.
- [ ] **05 `feat(core): add event and trace schemas`**: base event (`schema_version`, UUID `event_id`, `sequence`, UTC timestamp), discriminated payload union (`model_call`, `model_response`, `tool_call`, `tool_result`, `error`), `Trace` + version check, size limits & `truncated: true`, tests.
- [ ] **06 `feat(core): add redaction engine and rules`**: recursive `[REDACTED:<type>]` engine, known secret formats, auth/cookie headers & secret-like keys, custom regex patterns, `redact_event()` (no raw secret logging), positive/negative fixture tests.
- [ ] **07 `feat(storage): add sqlite models, alembic migration, and queries`**: SQLAlchemy models (`REPLAYOS_DATABASE_URL`, SQLite default), initial Alembic migration + indexes, idempotent `event_id` insert, ordered trace queries & cascade delete, tests.
- [ ] **08 `feat(collector): add secured ingestion and trace api`**: FastAPI app, `GET /health`, `0600` token auth, `Host` & CORS allowlist, `POST /v1/events` (single/batch, validation, authoritative redaction, size limits, idempotency), `GET`/`DELETE /v1/traces`, tests.
- [ ] **09 `feat(sdk): add python tracing sdk`**: trace/event recording (`event_id`, monotonic `sequence`), batched HTTP transport with token, best-effort redaction, failure safety, tests.
- [ ] **10 `feat(cli): add serve and trace commands`**: `replayos serve` (`127.0.0.1` default + bind warning), `traces list`, `traces show`, `traces delete` (`--yes`), tests.
- [ ] **11 `test: add e2e agent run, redaction test, and quickstart docs`**: simulated agent example (fakes only), e2e SDK -> collector -> CLI redaction test, update `README.md` quickstart.

## Later Phases

- **Phase 1 — Foundation Hardening**: JSON Schema export + generated TS types, OTLP HTTP/JSON adapter, git/hash file-change tracking (with deny-list), optional Postgres + Docker Compose, trace retention (`prune`, size cap).
- **Phase 2 — Dashboard**: Next.js execution list/detail, timeline, prompt/tool/error inspector, loop detection, file-diff viewer, safe escaping/sanitized rendering.
- **Phase 3 — Replay & Comparison**: `inspect` and `mock` replay (with divergence reporting), gated `live` replay (approval + allowlist + dry-run), tool-call sequence alignment & diffing.
- **Phase 4 — Integrations**: Read-only MCP server (untrusted-content labeling), TypeScript SDK, agent integrations, SDK docs.
- **Phase 5 — OSS Readiness**: Full CI coverage, Docker/install/contribution guides, architecture/security ADRs, public demo.
