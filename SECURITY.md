# Security Policy

## Local-First Security Model

ReplayOS is designed to run locally on your machine:
- The collector binds to `127.0.0.1` by default and validates `Host` and CORS headers.
- API routes (except `/health`) require the per-install bearer token stored in `.replayos/token` (`0600`).
- Secrets are redacted (`[REDACTED:<type>]`) in the SDK and again in the collector before persistence.
- Recorded trace data is treated as untrusted and rendered as escaped text in the dashboard.

## Reporting a Vulnerability

Please do **not** open a public GitHub issue for security vulnerabilities.  
Instead, report them privately via GitHub Security Advisories (or contact the repository maintainer directly) with steps to reproduce.
