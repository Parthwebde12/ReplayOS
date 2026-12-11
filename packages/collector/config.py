"""Configuration for the ReplayOS collector API."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from core import DEFAULT_MAX_EVENT_BYTES, DEFAULT_MAX_TRACE_BYTES, CustomPattern

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8742
DEFAULT_TOKEN_PATH = Path(".replayos/token")
DEFAULT_ALLOWED_HOSTS: tuple[str, ...] = ("127.0.0.1", "localhost", "[::1]", "::1")
DEFAULT_CORS_ORIGINS: tuple[str, ...] = (
    "http://127.0.0.1:3000",
    "http://localhost:3000",
)


@dataclass(frozen=True)
class CollectorConfig:
    """Runtime settings for the ReplayOS collector server."""

    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    database_url: str | None = None
    token_path: Path = DEFAULT_TOKEN_PATH
    token: str | None = None
    allowed_hosts: tuple[str, ...] = DEFAULT_ALLOWED_HOSTS
    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS
    max_event_bytes: int = DEFAULT_MAX_EVENT_BYTES
    max_trace_bytes: int = DEFAULT_MAX_TRACE_BYTES
    custom_redaction_patterns: tuple[CustomPattern, ...] = field(default_factory=tuple)
