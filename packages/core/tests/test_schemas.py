from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from core import (
    CURRENT_SCHEMA_VERSION,
    ErrorPayload,
    Event,
    ModelCallPayload,
    ModelResponsePayload,
    ToolCallPayload,
    ToolResultPayload,
    Trace,
    UnsupportedSchemaVersionError,
    migrate_trace_data,
    validate_schema_version,
)


def _base_envelope(event_type: str | None = None) -> dict[str, object]:
    data: dict[str, object] = {
        "schema_version": CURRENT_SCHEMA_VERSION,
        "event_id": str(uuid4()),
        "trace_id": "trace-1",
        "span_id": "span-1",
        "sequence": 0,
        "timestamp": datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
    }
    if event_type is not None:
        data["event_type"] = event_type
    return data


@pytest.mark.parametrize(
    ("payload_data", "expected_cls"),
    [
        (
            {
                "event_type": "model_call",
                "model": "gpt-4o",
                "messages": [{"role": "user", "content": "hi"}],
            },
            ModelCallPayload,
        ),
        (
            {
                "event_type": "model_response",
                "model": "gpt-4o",
                "content": "hello",
                "usage": {"prompt_tokens": 5, "completion_tokens": 2},
                "finish_reason": "stop",
            },
            ModelResponsePayload,
        ),
        (
            {
                "event_type": "tool_call",
                "tool_name": "read_file",
                "arguments": {"path": "README.md"},
            },
            ToolCallPayload,
        ),
        (
            {
                "event_type": "tool_result",
                "tool_name": "read_file",
                "output": "ok",
                "is_error": False,
                "duration_ms": 12.5,
            },
            ToolResultPayload,
        ),
        (
            {
                "event_type": "error",
                "error_type": "RuntimeError",
                "message": "boom",
                "traceback": "Traceback...",
            },
            ErrorPayload,
        ),
    ],
)
def test_event_payload_discriminated_union(
    payload_data: dict[str, object], expected_cls: type[object]
) -> None:
    event = Event.model_validate({**_base_envelope(), "payload": payload_data})
    assert isinstance(event.payload, expected_cls)
    assert event.event_type == payload_data["event_type"]
    assert event.timestamp.tzinfo == UTC


def test_event_rejects_naive_datetime() -> None:
    data = {
        **_base_envelope(),
        "timestamp": datetime(2026, 12, 10, 12, 0),
        "payload": {"event_type": "tool_call", "tool_name": "ls", "arguments": {}},
    }
    with pytest.raises(ValidationError, match="timezone-aware"):
        Event.model_validate(data)


def test_event_normalizes_aware_timestamp_to_utc() -> None:
    ist = timezone(timedelta(hours=5, minutes=30))
    data = {
        **_base_envelope(),
        "timestamp": datetime(2026, 12, 10, 17, 30, tzinfo=ist),
        "payload": {"event_type": "tool_call", "tool_name": "ls", "arguments": {}},
    }
    event = Event.model_validate(data)
    assert event.timestamp == datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def test_event_rejects_mismatched_event_type() -> None:
    data = {
        **_base_envelope(event_type="model_call"),
        "payload": {"event_type": "tool_call", "tool_name": "ls", "arguments": {}},
    }
    with pytest.raises(ValidationError, match="does not match"):
        Event.model_validate(data)


def test_unknown_newer_schema_version_rejected() -> None:
    data = {
        **_base_envelope(),
        "schema_version": CURRENT_SCHEMA_VERSION + 1,
        "payload": {"event_type": "tool_call", "tool_name": "ls", "arguments": {}},
    }
    with pytest.raises(ValidationError, match="Unsupported schema_version"):
        Event.model_validate(data)

    with pytest.raises(ValidationError, match="Unsupported schema_version"):
        Trace(trace_id="trace-1", schema_version=CURRENT_SCHEMA_VERSION + 5)

    with pytest.raises(UnsupportedSchemaVersionError, match="Unsupported schema_version"):
        validate_schema_version(CURRENT_SCHEMA_VERSION + 1)

    with pytest.raises(UnsupportedSchemaVersionError, match="Unsupported schema_version"):
        migrate_trace_data({"schema_version": CURRENT_SCHEMA_VERSION + 2, "trace_id": "t"})


def test_trace_validates_event_ownership_and_timestamps() -> None:
    started = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    event = Event(
        trace_id="trace-1",
        span_id="span-1",
        sequence=0,
        timestamp=started,
        payload=ToolCallPayload(tool_name="ls", arguments={}),
    )
    trace = Trace(
        trace_id="trace-1",
        name="demo",
        started_at=started,
        ended_at=started + timedelta(seconds=1),
        status="completed",
        events=[event],
    )
    assert trace.events[0].sequence == 0

    with pytest.raises(ValidationError, match="earlier than started_at"):
        Trace(
            trace_id="trace-1",
            started_at=started,
            ended_at=started - timedelta(seconds=1),
        )

    other_event = event.model_copy(update={"trace_id": "trace-other"})
    with pytest.raises(ValidationError, match="does not match trace"):
        Trace(trace_id="trace-1", started_at=started, events=[other_event])
