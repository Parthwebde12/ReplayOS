# ReplayOS 3-Day Fast-Track Roadmap

Built to ship a working local-first MVP (SDK -> Collector -> SQLite -> CLI -> Replay/Compare -> Minimal Dashboard) in **2–3 days** while keeping `AGENTS.md` security & schema rules intact.

Work **one milestone (`M*`) at a time**. After each milestone, `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy .` must pass.

## Completed Setup

- [x] **01–03 Repo, `uv` workspace & tooling**: `.gitignore`, Apache-2.0 `LICENSE`, `README.md`, `core`/`storage`/`collector`/`sdk-python`/`cli` packages, `ruff`, `mypy` (strict `core`), `pytest` smoke tests.

## Day 1 — Vertical Slice (Schema, Redaction, Collector, SDK, CLI)

- [x] **M1 `core` schemas & redaction**: `Event` (UTC timestamp, `event_id`, `sequence`, discriminated payload union: `model_call`, `model_response`, `tool_call`, `tool_result`, `error`), `Trace` + `schema_version` check, 1 MB truncation (`truncated: true`), recursive `[REDACTED:<type>]` engine (secret formats, auth/cookie headers, secret keys, custom regexes, no secret logging) + unit/fixture tests.
- [x] **M2 `storage` & `collector`**: SQLite models (`REPLAYOS_DATABASE_URL`), Alembic initial migration, idempotent `event_id` insert, `sequence`-ordered queries & cascade delete; FastAPI collector (`127.0.0.1`, `/health`, `0600` token auth, `Host` & CORS guards, `POST /v1/events`, `GET`/`DELETE /v1/traces`) + tests.
- [x] **M3 `sdk-python`, `cli` & E2E test**: Batched SDK with client-side redaction & failure safety; CLI (`replayos serve`, `traces list`, `traces show`, `traces delete --yes`); simulated fake-agent E2E redaction test + `README.md` quickstart.

## Day 2 — Replay, Comparison & Git File Diffs

- [x] **M4 `replay` engine**: `inspect` mode (step-through) and `mock` mode (re-run against recorded tool outputs, report arg/name divergences; never auto-execute real tools); gated `live` mode skeleton (explicit per-run approval + allowlist + dry-run preview) + tests.
- [x] **M5 `compare` engine & CLI**: LCS alignment on `(tool_name, normalized_args)`, output/error diff blocks, `replayos replay` and `replayos compare` CLI commands + tests.
- [ ] **M6 Git file-change tracking & retention**: Capture before/after `git diff` at tool-call boundaries (withholding `.env*`, `*.pem`, `*.key`, `id_*` contents) and `replayos traces prune --older-than` + tests.

## Day 3 — Minimal Dashboard, CI & Release Polish

- [ ] **M7 Minimal Next.js dashboard (`apps/dashboard`)**: Export JSON Schema -> generated TS types (`replayos schema export`), execution list, trace event timeline/inspector (escaped text only), and run comparison view wired to the local collector API.
- [ ] **M8 GitHub Actions CI & final demo**: `.github/workflows/ci.yml` (`ruff`, `mypy`, `pytest`, dashboard checks), runnable demo script, and updated `README.md`.

## Post-MVP (Deferred Beyond Day 3)

- OTLP HTTP/JSON ingestion adapter, PostgreSQL + `docker compose`, non-git hash snapshots, TypeScript SDK, read-only MCP server, loop detection UI, and full OSS/ADR docs.
