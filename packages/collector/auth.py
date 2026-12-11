"""Per-install bearer token authentication for the ReplayOS collector."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from fastapi import HTTPException, status


def load_or_create_token(token_path: Path) -> str:
    """Load the local collector token or generate one with 0600 permissions."""
    if token_path.exists():
        existing = token_path.read_text(encoding="utf-8").strip()
        if existing:
            return existing

    token_path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    token_path.write_text(f"{token}\n", encoding="utf-8")
    os.chmod(token_path, 0o600)
    return token


def verify_bearer_header(authorization: str | None, expected_token: str) -> None:
    """Validate an Authorization: Bearer <token> header in constant time."""
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token or not secrets.compare_digest(token, expected_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
