"""Trace container model and schema migration helpers."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from core.events import (
    CURRENT_SCHEMA_VERSION,
    Event,
    ensure_utc_datetime,
    validate_schema_version,
)

TraceStatus = Literal["running", "completed", "error"]


def migrate_trace_data(data: dict[str, Any]) -> dict[str, Any]:
    """Validate and migrate raw trace dictionaries from older supported versions."""
    raw_version = data.get("schema_version", CURRENT_SCHEMA_VERSION)
    if isinstance(raw_version, bool) or not isinstance(raw_version, int):
        raise ValueError(f"schema_version must be an integer, got {raw_version!r}")
    validate_schema_version(raw_version)
    return dict(data)


class Trace(BaseModel):
    """Recorded execution trace containing ordered events."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = Field(default=CURRENT_SCHEMA_VERSION)
    trace_id: str = Field(min_length=1, max_length=128)
    name: str | None = None
    agent_name: str | None = None
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    ended_at: datetime | None = None
    status: TraceStatus = "running"
    metadata: dict[str, Any] = Field(default_factory=dict)
    events: list[Event] = Field(default_factory=list)

    @field_validator("schema_version")
    @classmethod
    def _check_schema_version(cls, value: int) -> int:
        return validate_schema_version(value)

    @field_validator("started_at")
    @classmethod
    def _check_started_at(cls, value: datetime) -> datetime:
        return ensure_utc_datetime(value)

    @field_validator("ended_at")
    @classmethod
    def _check_ended_at(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return ensure_utc_datetime(value)

    @model_validator(mode="after")
    def _validate_trace(self) -> Trace:
        if self.ended_at is not None and self.ended_at < self.started_at:
            raise ValueError("ended_at cannot be earlier than started_at")
        for event in self.events:
            if event.trace_id != self.trace_id:
                raise ValueError(
                    f"event {event.event_id} trace_id '{event.trace_id}' "
                    f"does not match trace '{self.trace_id}'"
                )
        return self
