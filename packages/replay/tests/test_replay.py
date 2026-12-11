from datetime import UTC, datetime

from core import Event, ToolCallPayload, ToolResultPayload, Trace
from replay import inspect_trace


def test_inspect_trace_orders_events_read_only() -> None:
    ts = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    trace = Trace(
        trace_id="trace-replay",
        started_at=ts,
        events=[
            Event(
                trace_id="trace-replay",
                span_id="s1",
                sequence=1,
                timestamp=ts,
                payload=ToolResultPayload(tool_name="read_file", output="ok"),
            ),
            Event(
                trace_id="trace-replay",
                span_id="s1",
                sequence=0,
                timestamp=ts,
                payload=ToolCallPayload(tool_name="read_file", arguments={"path": "a.py"}),
            ),
        ],
    )
    steps = inspect_trace(trace)
    assert [s.event.sequence for s in steps] == [0, 1]
