from datetime import UTC, datetime

from core import Event, ToolCallPayload, ToolResultPayload, Trace
from replay import MockReplayer, inspect_trace, prepare_live_replay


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


def test_mock_replay_matches_and_surfaces_divergences() -> None:
    ts = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    trace = Trace(
        trace_id="trace-mock",
        started_at=ts,
        events=[
            Event(
                trace_id="trace-mock",
                span_id="s1",
                sequence=0,
                timestamp=ts,
                payload=ToolCallPayload(tool_name="read_file", arguments={"path": "a.py"}),
            ),
            Event(
                trace_id="trace-mock",
                span_id="s1",
                sequence=1,
                timestamp=ts,
                payload=ToolResultPayload(tool_name="read_file", output="file-contents"),
            ),
        ],
    )

    replayer = MockReplayer(trace)
    assert replayer.call_tool("read_file", {"path": "a.py"}).output == "file-contents"
    assert replayer.call_tool("ls", {"path": "."}).is_error is True
    summary = replayer.finish()
    assert summary.matched_calls == 1
    assert summary.divergences[0].reason == "unexpected extra tool call"

    replayer2 = MockReplayer(trace)
    assert replayer2.call_tool("read_file", {"path": "b.py"}).is_error is True
    assert replayer2.finish().divergences[0].reason == "tool arguments mismatch"

    replayer3 = MockReplayer(trace)
    assert replayer3.call_tool("write_file", {"path": "a.py"}).is_error is True
    assert replayer3.finish().divergences[0].reason == "tool name mismatch"


def test_live_replay_requires_approval_and_allowlist() -> None:
    ts = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    trace = Trace(
        trace_id="trace-live",
        started_at=ts,
        events=[
            Event(
                trace_id="trace-live",
                span_id="s1",
                sequence=0,
                timestamp=ts,
                payload=ToolCallPayload(tool_name="read_file", arguments={"path": "a.py"}),
            )
        ],
    )
    assert prepare_live_replay(trace, allowlist={"read_file"}, approved=False).can_execute is False
    blocked = prepare_live_replay(trace, allowlist={"ls"}, approved=True)
    assert blocked.can_execute is False
    assert blocked.steps[0].allowed is False
    allowed = prepare_live_replay(trace, allowlist={"read_file"}, approved=True)
    assert allowed.can_execute is True
    assert allowed.steps[0].allowed is True
