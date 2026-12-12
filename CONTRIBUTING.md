# Contributing to ReplayOS

Thanks for contributing to ReplayOS!

## Local Setup

```bash
# Python backend, SDK, and CLI
uv sync

# Next.js dashboard (optional)
npm --prefix apps/dashboard install
```

## Running Checks

All PRs must pass lint, formatting, type checks, and tests:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy .
uv run pytest
npm --prefix apps/dashboard run typecheck
npm --prefix apps/dashboard run build
```

## Conventions

- **Architecture:** Modules depend only downward on `core` (`packages/core` has no I/O frameworks). See [AGENTS.md](AGENTS.md) for full guidelines.
- **Commits:** Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
- **Security:** Never commit `.env` files, keys, tokens, or local `.replayos/` databases. Tests must never execute real tools or make live network calls.
- **Pull Requests:** Keep PRs small and focused, and include tests for new behavior or redaction rules.
