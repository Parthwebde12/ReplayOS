# ReplayOS Roadmap

Local-first AI agent debugging & replay toolkit. Built on the `AGENTS.md` security & schema conventions.

## Status

**MVP vertical slice complete** — all Day 1–3 milestones (M1–M8) are implemented and verified:
- 54 tests passing, `ruff` clean, `mypy` clean
- `core` schemas + redaction, `storage`/SQLite + Alembic, `collector` FastAPI API, `sdk-python`/`cli`, `replay` engine, `compare` engine, minimal Next.js dashboard, GitHub Actions CI

See `AGENTS.md` for conventions and `README.md` for the quickstart.

---

## Completed — MVP Vertical Slice (M1–M8)

### Day 1 — Vertical Slice (Schema, Redaction, Collector, SDK, CLI)

- [x] **Setup**: Repo, `uv` workspace & tooling — `.gitignore`, Apache-2.0 `LICENSE`, `README.md`, `core`/`storage`/`collector`/`sdk-python`/`cli` packages, `ruff`, `mypy` (strict `core`), `pytest` smoke tests.
- [x] **M1 `core` schemas & redaction**: `Event` (UTC timestamp, `event_id`, `sequence`, discriminated payload union: `model_call`, `model_response`, `tool_call`, `tool_result`, `error`), `Trace` + `schema_version` check, 1 MB truncation (`truncated: true`), recursive `[REDACTED:<type>]` engine (secret formats, auth/cookie headers, secret keys, custom regexes, no secret logging) + unit/fixture tests.
- [x] **M2 `storage` & `collector`**: SQLite models (`REPLAYOS_DATABASE_URL`), Alembic initial migration, idempotent `event_id` insert, `sequence`-ordered queries & cascade delete; FastAPI collector (`127.0.0.1`, `/health`, `0600` token auth, `Host` & CORS guards, `POST /v1/events`, `GET`/`DELETE /v1/traces`) + tests.
- [x] **M3 `sdk-python`, `cli` & E2E test**: Batched SDK with client-side redaction & failure safety; CLI (`replayos serve`, `traces list`, `traces show`, `traces delete --yes`); simulated fake-agent E2E redaction test + `README.md` quickstart.

### Day 2 — Replay, Comparison & Git File Diffs

- [x] **M4 `replay` engine**: `inspect` mode (step-through) and `mock` mode (re-run against recorded tool outputs, report arg/name divergences; never auto-execute real tools); gated `live` mode skeleton (explicit per-run approval + allowlist + dry-run preview) + tests.
- [x] **M5 `compare` engine & CLI**: LCS alignment on `(tool_name, normalized_args)`, output/error diff blocks, `replayos replay` and `replayos compare` CLI commands + tests.
- [x] **M6 Git file-change tracking & retention**: Capture before/after `git diff` at tool-call boundaries (withholding `.env*`, `*.pem`, `*.key`, `id_*` contents) and `replayos traces prune --older-than` + tests.

### Day 3 — Minimal Dashboard, CI & Release Polish

- [x] **M7 Minimal Next.js dashboard (`apps/dashboard`)**: execution list, trace event timeline/inspector (escaped text only), wired to the local collector API. *(Run comparison view & TS codegen deferred to polish.)*
- [x] **M8 GitHub Actions CI & final demo**: `.github/workflows/ci.yml` (`ruff`, `mypy`, `pytest`, dashboard checks), runnable demo script, and updated `README.md`.

---

## Current Focus — Dashboard Upgrades (M9)

- [x] **M9a Collector compare endpoint**: `GET /v1/compare?left=<id>&right=<id>` returning `compare_traces` blocks/diffs + tests.
- [ ] **M9b Loop detection & file-diff viewer**: flag repeated `(tool_name, args)` loops (3+) in timeline and render git diffs safely in `apps/dashboard`.
- [x] **M9c Run comparison UI**: side-by-side trace comparison tab in `apps/dashboard` wired to `/v1/compare`.

---

## Next — TypeScript SDK (M10)

- [x] **M10a Package & types**: `packages/sdk-typescript/` (`package.json`, `tsconfig.json`, `src/types.ts` matching `packages/core`).
- [x] **M10b Client-side redaction**: `src/redaction.ts` for best-effort `[REDACTED:<type>]` scrubbing.
- [x] **M10c Client & transport**: `ReplayClient`, `TraceRecorder`, batching, and failure-safe `fetch` transport (`src/client.ts`, `src/index.ts`).
- [x] **M10d Tests & CI**: `tests/sdk.test.ts` (`node:test`), `typecheck`, and CI workflow job.

---

## Next — Read-Only MCP Server (M11)

- [x] **M11a Package & workspace**: `packages/mcp-server/` (`replayos-mcp`) registered in root `pyproject.toml`.
- [x] **M11b Stdlib stdio JSON-RPC 2.0 server**: `initialize`, `notifications/initialized`, `tools/list`, `tools/call` over `stdio` (zero new dependencies).
- [x] **M11c Read-only tools & untrusted-data boundary**: `list_traces`, `get_trace`, `get_trace_summary`, and `compare_traces` with all trace/diff outputs wrapped as untrusted data (`untrusted_data: true`).
- [x] **M11d CLI & tests**: `replayos mcp` command in `packages/cli` and unit/protocol tests in `packages/mcp-server/tests/`.

---

## Post-MVP (Deferred)

- OTLP HTTP/JSON ingestion adapter, PostgreSQL + `docker compose`, non-git hash snapshots, and full OSS/ADR docs.
