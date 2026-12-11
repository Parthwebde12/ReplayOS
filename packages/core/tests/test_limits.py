from datetime import UTC, datetime
from uuid import UUID

import pytest

from core import (
    Event,
    ModelCallPayload,
    ToolResultPayload,
    enforce_event_size_limit,
    measure_event_bytes,
)


def _make_tool_result(output: object) -> Event:
    return Event(
        event_id=UUID("11111111-1111-4111-8111-111111111111"),
        trace_id="trace-limit",
        span_id="span-1",
        sequence=1,
        timestamp=datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
        payload=ToolResultPayload(tool_name="read_file", output=output),
    )


def test_event_under_and_at_limit_not_truncated() -> None:
    event = _make_tool_result("short output")
    exact_size = measure_event_bytes(event)

    under = enforce_event_size_limit(event, max_bytes=exact_size + 50)
    assert under.truncated is False
    assert under.original_size_bytes is None
    assert under == event

    at_limit = enforce_event_size_limit(event, max_bytes=exact_size)
    assert at_limit.truncated is False
    assert at_limit.original_size_bytes is None
    assert at_limit == event


def test_event_over_limit_is_truncated_with_original_size() -> None:
    big_text = "x" * 10_000
    event = _make_tool_result(big_text)
    original_size = measure_event_bytes(event)

    result = enforce_event_size_limit(event, max_bytes=1024)
    assert result.truncated is True
    assert result.original_size_bytes == original_size
    assert measure_event_bytes(result) <= 1024
    assert isinstance(result.payload, ToolResultPayload)
    assert isinstance(result.payload.output, str)
    assert "[TRUNCATED]" in result.payload.output


def test_large_list_payload_is_truncated() -> None:
    event = Event(
        trace_id="trace-list",
        span_id="span-1",
        sequence=0,
        timestamp=datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
        payload=ModelCallPayload(
            model="gpt-4o",
            messages=[{"role": "user", "content": f"msg-{i}-" + ("y" * 200)} for i in range(40)],
        ),
    )
    original_size = measure_event_bytes(event)
    result = enforce_event_size_limit(event, max_bytes=1024)
    assert result.truncated is True
    assert result.original_size_bytes == original_size
    assert measure_event_bytes(result) <= 1024


def test_invalid_max_bytes_raises() -> None:
    event = _make_tool_result("ok")
    with pytest.raises(ValueError, match="max_bytes"):
        enforce_event_size_limit(event, max_bytes=0)
