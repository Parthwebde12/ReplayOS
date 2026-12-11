"""Event schemas and discriminated payloads for ReplayOS."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CURRENT_SCHEMA_VERSION = 1

EventType = Literal[
    "model_call",
    "model_response",
    "tool_call",
    "tool_result",
    "error",
]


class UnsupportedSchemaVersionError(ValueError):
    """Raised when an event or trace carries a newer unsupported schema_version."""


def validate_schema_version(version: int) -> int:
    """Validate schema_version against CURRENT_SCHEMA_VERSION."""
    if version < 1:
        raise ValueError(f"schema_version must be >= 1, got {version}")
    if version > CURRENT_SCHEMA_VERSION:
        raise UnsupportedSchemaVersionError(
            f"Unsupported schema_version {version}; maximum supported is {CURRENT_SCHEMA_VERSION}"
        )
    return version


def ensure_utc_datetime(value: datetime) -> datetime:
    """Reject naive datetimes and normalize timezone-aware datetimes to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware (UTC)")
    return value.astimezone(UTC)


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelCallPayload(_StrictModel):
    """Payload recorded when an agent sends a request to a model."""

    event_type: Literal["model_call"] = "model_call"
    model: str = Field(min_length=1)
    messages: list[dict[str, Any]] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)


class ModelResponsePayload(_StrictModel):
    """Payload recorded when a model returns a response."""

    event_type: Literal["model_response"] = "model_response"
    model: str = Field(min_length=1)
    content: Any = None
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    usage: dict[str, int] = Field(default_factory=dict)
    finish_reason: str | None = None
    latency_ms: float | None = Field(default=None, ge=0.0)


class ToolCallPayload(_StrictModel):
    """Payload recorded when an agent invokes a tool."""

    event_type: Literal["tool_call"] = "tool_call"
    tool_name: str = Field(min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolResultPayload(_StrictModel):
    """Payload recorded when a tool returns a result or error."""

    event_type: Literal["tool_result"] = "tool_result"
    tool_name: str = Field(min_length=1)
    output: Any = None
    is_error: bool = False
    duration_ms: float | None = Field(default=None, ge=0.0)


class ErrorPayload(_StrictModel):
    """Payload recorded when an unhandled or agent-level error occurs."""

    event_type: Literal["error"] = "error"
    error_type: str = Field(min_length=1)
    message: str
    traceback: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


EventPayload = Annotated[
    ModelCallPayload | ModelResponsePayload | ToolCallPayload | ToolResultPayload | ErrorPayload,
    Field(discriminator="event_type"),
]


class Event(_StrictModel):
    """Canonical trace event envelope shared across SDK, collector, and storage."""

    schema_version: int = Field(default=CURRENT_SCHEMA_VERSION)
    event_id: UUID = Field(default_factory=uuid4)
    trace_id: str = Field(min_length=1, max_length=128)
    span_id: str = Field(min_length=1, max_length=128)
    parent_span_id: str | None = Field(default=None, min_length=1, max_length=128)
    sequence: int = Field(ge=0)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    event_type: EventType | None = None
    payload: EventPayload
    truncated: bool = False
    original_size_bytes: int | None = Field(default=None, ge=0)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("schema_version")
    @classmethod
    def _check_schema_version(cls, value: int) -> int:
        return validate_schema_version(value)

    @field_validator("timestamp")
    @classmethod
    def _check_timestamp(cls, value: datetime) -> datetime:
        return ensure_utc_datetime(value)

    @model_validator(mode="after")
    def _sync_event_type(self) -> Event:
        payload_type = self.payload.event_type
        if self.event_type is None:
            self.event_type = payload_type
        elif self.event_type != payload_type:
            raise ValueError(
                f"event_type '{self.event_type}' does not match payload '{payload_type}'"
            )
        return self
