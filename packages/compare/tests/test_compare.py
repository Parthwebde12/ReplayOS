from datetime import UTC, datetime

from compare import extract_tool_calls
from core import Event, ToolCallPayload, ToolResultPayload, Trace


def test_extract_tool_calls_normalizes_args_and_pairs_results() -> None:
    ts = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)
    trace = Trace(
        trace_id="t1",
        started_at=ts,
        events=[
            Event(
                trace_id="t1",
                span_id="s1",
                sequence=0,
                timestamp=ts,
                payload=ToolCallPayload(tool_name="read", arguments={"b": 2, "a": 1}),
            ),
            Event(
                trace_id="t1",
                span_id="s1",
                sequence=1,
                timestamp=ts,
                payload=ToolResultPayload(tool_name="read", output="ok", is_error=False),
            ),
        ],
    )
    calls = extract_tool_calls(trace)
    assert len(calls) == 1
    assert calls[0].key == ("read", '{"a": 1, "b": 2}')
    assert calls[0].output == "ok"
